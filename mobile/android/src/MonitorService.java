package com.zheyang.ideaagent.android;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public final class MonitorService extends Service implements SensorEventListener {
    static final String STOP = "com.zheyang.ideaagent.android.STOP";
    static final int QUESTION_NOTIFICATION = 2;
    private static final String TAG = "IdeaAgentImu";
    private static final String MONITOR_CHANNEL = "monitor";
    private static final String QUESTION_CHANNEL = "questions";
    private static final int MONITOR_NOTIFICATION = 1;
    private static final int SAMPLE_PERIOD_MICROS = 20_000;

    static volatile JSONObject session;
    static volatile String status = "连接后自动等待会议问题";
    static volatile String meetingTitle = "这次会议";

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayDeque<Sample> samples = new ArrayDeque<>(128);
    private volatile boolean running;
    private SensorManager sensors;
    private Sensor accelerometer;
    private boolean sampling;
    private PowerManager.WakeLock wakeLock;
    private NotificationManager notifications;
    private ScheduledThreadPoolExecutor worker;
    private MobileApi api;
    private boolean manualStop;

    // The worker owns the upload sequence and prompt notification state.
    private String sessionId = "";
    private long nextSequence;
    private long lastUploadedTimestamp;
    private String notifiedSession = "";
    private long nextIdlePoll;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        SharedPreferences settings = MobileApi.settings(this);
        if (intent != null && STOP.equals(intent.getAction())) {
            requestStop(settings);
            return START_NOT_STICKY;
        }
        if (manualStop) {
            return START_NOT_STICKY;
        }
        if (!settings.getBoolean("enabled", false)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (running) {
            return START_STICKY;
        }

        notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(
                MONITOR_CHANNEL, "监听状态", NotificationManager.IMPORTANCE_LOW));
        NotificationChannel questions = new NotificationChannel(
                QUESTION_CHANNEL, "待确认问题", NotificationManager.IMPORTANCE_HIGH);
        questions.enableVibration(true);
        notifications.createNotificationChannel(questions);
        startForeground(MONITOR_NOTIFICATION, monitorNotification());

        sensors = getSystemService(SensorManager.class);
        accelerometer = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (accelerometer == null) {
            status = "手机未提供三轴加速度传感器";
            settings.edit().putBoolean("enabled", false).apply();
            stopSelf();
            return START_NOT_STICKY;
        }

        // The same lock keeps 2-second polling and the accelerometer alive with the screen off.
        wakeLock = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "IdeaAgent:Imu");
        wakeLock.acquire();
        api = new MobileApi(settings);
        status = "正在连接电脑";
        running = true;
        worker = new ScheduledThreadPoolExecutor(1);
        worker.setContinueExistingPeriodicTasksAfterShutdownPolicy(false);
        worker.scheduleWithFixedDelay(this::tick, 0, 500, TimeUnit.MILLISECONDS);
        Log.i(TAG, "service started sensor=" + accelerometer.getName() + " wakeUp=" + accelerometer.isWakeUpSensor());
        return START_STICKY;
    }

    private void requestStop(SharedPreferences settings) {
        if (manualStop) {
            return;
        }
        manualStop = true;
        running = false;
        status = "正在停止监听";
        stopSampling();
        Runnable finish = () -> {
            settings.edit().putBoolean("enabled", false).apply();
            status = "监听已停止";
            stopSelf();
        };
        if (worker == null) {
            finish.run();
            return;
        }
        worker.execute(() -> {
            try {
                if (!sessionId.isEmpty()) {
                    api.request(MobileApi.sessionPath(sessionId, "stop"), new JSONObject());
                }
            } catch (IOException | JSONException error) {
                Log.w(TAG, "server session stop not acknowledged");
            } finally {
                main.post(finish);
            }
        });
    }

    private PendingIntent openApp() {
        Intent intent = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification monitorNotification() {
        Intent stop = new Intent(this, MonitorService.class).setAction(STOP);
        PendingIntent stopAction = PendingIntent.getService(this, 1, stop, PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, MONITOR_CHANNEL)
                .setSmallIcon(android.R.drawable.ic_menu_compass)
                .setContentTitle("IdeaAgent 自动监听已开启")
                .setContentText("有会议问题时采集加速度，走停后提醒")
                .setContentIntent(openApp())
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "停止监听", stopAction).build())
                .build();
    }

    private void tick() {
        if (!running) {
            return;
        }
        try {
            if (session != null && session.optBoolean("active")) {
                uploadSamples();
            } else if (SystemClock.elapsedRealtime() >= nextIdlePoll) {
                nextIdlePoll = SystemClock.elapsedRealtime() + 2000;
                pollStatus();
            }
        } catch (MobileApi.HttpError error) {
            if (error.code == 404 || error.code == 409) {
                updateSession(null);
            }
            reportFailure(error);
        } catch (IOException | JSONException error) {
            reportFailure(error);
        }
    }

    private void reportFailure(Exception error) {
        if (running) {
            status = "连接中断，自动重试 · " + (error instanceof MobileApi.HttpError
                    ? error.getMessage() : error.getClass().getSimpleName());
            Log.w(TAG, status);
        }
    }

    private void pollStatus() throws IOException, JSONException {
        JSONObject response = api.request("/status", null);
        meetingTitle = response.optString("meeting_title", "这次会议");
        JSONObject current = response.optJSONObject("session");
        if (response.optBoolean("can_start") && (current == null ||
                (!current.optBoolean("active") && !current.optBoolean("prompt_ready")))) {
            current = api.request("/session/start", new JSONObject());
        }
        updateSession(current);
    }

    private void updateSession(JSONObject current) {
        String id = current == null ? "" : current.optString("session_id");
        if (!id.equals(sessionId)) {
            sessionId = id;
            nextSequence = current == null ? 0 : current.optLong("last_seq", -1) + 1;
            lastUploadedTimestamp = 0;
        }
        if (!running) {
            return;
        }
        session = current;
        boolean active = current != null && current.optBoolean("active");
        boolean prompt = current != null && current.optBoolean("prompt_ready");
        if (active) {
            status = current.optLong("last_seq", -1) >= 0 ? "正在采集三轴加速度" : "正在启动三轴加速度采集";
        } else {
            status = prompt ? "待确认问题已就绪" : "等待会议问题";
        }
        main.post(() -> setSampling(active));
        if (prompt && !id.equals(notifiedSession)) {
            notifiedSession = id;
            if (!current.optBoolean("prompt_opened")) {
                notifications.notify(QUESTION_NOTIFICATION, new Notification.Builder(this, QUESTION_CHANNEL)
                        .setSmallIcon(android.R.drawable.ic_dialog_info)
                        .setContentTitle("IdeaAgent 有问题待确认")
                        .setContentText("已检测到步行后停稳，点击查看问题")
                        .setContentIntent(openApp())
                        .setAutoCancel(true)
                        .build());
                Log.i(TAG, "question notification posted");
            }
        } else if (!prompt && !notifiedSession.isEmpty()) {
            notifiedSession = "";
            notifications.cancel(QUESTION_NOTIFICATION);
        }
    }

    private void setSampling(boolean enabled) {
        if (!running || sampling == enabled) {
            return;
        }
        if (enabled) {
            sampling = sensors.registerListener(this, accelerometer, SAMPLE_PERIOD_MICROS, 0, main);
            if (!sampling) {
                status = "加速度传感器启动失败";
            }
        } else {
            stopSampling();
        }
    }

    private void stopSampling() {
        if (sampling) {
            sensors.unregisterListener(this);
            sampling = false;
        }
        synchronized (samples) {
            samples.clear();
        }
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (!sampling) {
            return;
        }
        synchronized (samples) {
            if (samples.size() == 128) {
                samples.removeFirst();
            }
            samples.addLast(new Sample(event.timestamp / 1_000_000, event.values));
        }
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) { }

    private void uploadSamples() throws IOException, JSONException {
        JSONArray batch = new JSONArray();
        long first = 0;
        long last = lastUploadedTimestamp;
        long maxGap = 0;
        synchronized (samples) {
            while (!samples.isEmpty() && batch.length() < 64) {
                Sample sample = samples.removeFirst();
                if (sample.timestamp <= last) {
                    continue;
                }
                if (first == 0) {
                    first = sample.timestamp;
                }
                if (last != 0) {
                    maxGap = Math.max(maxGap, sample.timestamp - last);
                }
                last = sample.timestamp;
                batch.put(new JSONObject().put("timestamp", last)
                        .put("ax", sample.x).put("ay", sample.y).put("az", sample.z));
            }
        }
        if (batch.length() == 0) {
            return;
        }
        long sequence = nextSequence++;
        JSONObject current = api.request(MobileApi.sessionPath(sessionId, "samples"),
                new JSONObject().put("seq", sequence).put("samples", batch));
        lastUploadedTimestamp = last;
        Log.d(TAG, "upload seq=" + sequence + " ack=" + current.optLong("last_seq", -1)
                + " count=" + batch.length() + " first_ms=" + first + " last_ms=" + last + " max_gap_ms=" + maxGap);
        updateSession(current);
    }

    @Override
    public void onDestroy() {
        running = false;
        stopSampling();
        session = null;
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
        if (notifications != null) {
            notifications.cancel(QUESTION_NOTIFICATION);
        }
        if (worker != null) {
            worker.shutdown();
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        Log.i(TAG, "service stopped");
        super.onDestroy();
    }

    private static final class Sample {
        final long timestamp;
        final float x;
        final float y;
        final float z;

        Sample(long timestamp, float[] values) {
            this.timestamp = timestamp;
            x = values[0];
            y = values[1];
            z = values[2];
        }
    }
}
