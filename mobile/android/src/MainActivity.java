package com.zheyang.ideaagent.android;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.MotionEvent;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.IOException;
import java.net.MalformedURLException;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final List<EditText> answerFields = new ArrayList<>();
    private final List<Button> voiceButtons = new ArrayList<>();
    private final List<String> speechQueue = new ArrayList<>();
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            renderStatus();
            main.postDelayed(this, 500);
        }
    };
    private SharedPreferences settings;
    private EditText server;
    private EditText token;
    private Button connect;
    private Button stop;
    private TextView status;
    private TextView feedback;
    private LinearLayout questionPanel;
    private Button submit;
    private Button later;
    private JSONArray questions;
    private String questionSession = "";
    private String handledSession = "";
    private String invitationSession = "";
    private long retryOpenAfter;
    private boolean busy;
    private TextToSpeech speech;
    private boolean speechReady;
    private SpeechRecognizer recognizer;
    private EditText voiceTarget;
    private Button voiceButton;
    private String answerBeforeVoice;
    private final Runnable voiceTimeout = () -> {
        cancelVoice();
        feedback.setText("系统语音接口未响应，请重试或使用键盘输入。");
    };

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        settings = MobileApi.settings(this);
        ScrollView scroll = new ScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(24), dp(28), dp(24), dp(24));
        scroll.addView(content);
        setContentView(scroll);

        TextView heading = text(content, "IdeaAgent 运动触发", 26);
        heading.setTypeface(null, Typeface.BOLD);
        server = field(content, "电脑地址，例如 http://192.168.1.8:4344", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        server.setText(settings.getString("server", ""));
        token = field(content, "PHYSIO_TOKEN", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setText(settings.getString("token", ""));
        connect = button(content, "连接并自动监听", this::connect);
        stop = button(content, "停止监听", this::stopMonitoring);
        status = text(content, "", 17);
        questionPanel = new LinearLayout(this);
        questionPanel.setOrientation(LinearLayout.VERTICAL);
        content.addView(questionPanel);
        feedback = text(content, "", 15);
        speech = new TextToSpeech(this, result -> {
            if (isDestroyed()) return;
            int language = result == TextToSpeech.SUCCESS ? speech.setLanguage(Locale.SIMPLIFIED_CHINESE) : -1;
            speechReady = language >= TextToSpeech.LANG_AVAILABLE;
            if (speechReady) playSpeech();
            else feedback.setText("手机语音播报暂不可用，可阅读屏幕上的问题。");
        });
        speech.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) { }
            @Override public void onDone(String id) { }
            @Override public void onError(String id) {
                main.post(() -> {
                    if (!isDestroyed()) feedback.setText("语音播报失败，可阅读屏幕上的问题。");
                });
            }
        });
        renderStatus();
    }

    @Override protected void onResume() {
        super.onResume();
        if (settings.getBoolean("enabled", false)) {
            startForegroundService(new Intent(this, MonitorService.class));
        }
        main.post(refresh);
    }

    @Override protected void onPause() {
        main.removeCallbacks(refresh);
        stopSpeech();
        cancelVoice();
        super.onPause();
    }

    @Override protected void onDestroy() {
        if (recognizer != null) recognizer.destroy();
        if (speech != null) speech.shutdown();
        worker.shutdown();
        super.onDestroy();
    }

    private void connect() {
        String address = server.getText().toString().trim();
        String secret = token.getText().toString().trim();
        try {
            URL url = new URL(address);
            if (!(url.getProtocol().equals("http") || url.getProtocol().equals("https")) || url.getHost().isEmpty()
                    || url.getUserInfo() != null || url.getQuery() != null || url.getRef() != null
                    || !(url.getPath().isEmpty() || url.getPath().equals("/"))) {
                throw new MalformedURLException();
            }
        } catch (MalformedURLException error) {
            feedback.setText("请输入以 http:// 或 https:// 开头的电脑地址和端口");
            return;
        }
        if (secret.isEmpty()) {
            feedback.setText("请输入 PHYSIO_TOKEN");
            return;
        }
        if (address.endsWith("/")) {
            address = address.substring(0, address.length() - 1);
        }
        settings.edit().putString("server", address).putString("token", secret).putBoolean("enabled", true).apply();
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(token.getWindowToken(), 0);
        feedback.setText("");
        startForegroundService(new Intent(this, MonitorService.class));
    }

    private void stopMonitoring() {
        startService(new Intent(this, MonitorService.class).setAction(MonitorService.STOP));
    }

    private void renderStatus() {
        boolean enabled = settings.getBoolean("enabled", false);
        server.setEnabled(!enabled && !busy && questions == null);
        token.setEnabled(!enabled && !busy && questions == null);
        connect.setEnabled(!enabled && !busy);
        stop.setEnabled(enabled && !busy && !MonitorService.status.equals("正在停止监听"));
        JSONObject session = MonitorService.session;
        String message = MonitorService.status;
        if (session != null && session.optBoolean("active")) {
            long sequence = session.optLong("last_seq", -1);
            if (sequence >= 0) {
                message += " · 上传 #" + sequence;
            }
            JSONObject inference = session.optJSONObject("inference");
            if (inference != null) {
                message += "\n步行 " + Math.round(inference.optDouble("walking_probability", 0) * 100)
                        + "% · 静止 " + Math.round(inference.optDouble("still_probability", 0) * 100) + "%";
            }
        }
        status.setText(message);
        if (enabled && hasWindowFocus() && !busy && questions == null && session != null && session.optBoolean("prompt_ready")) {
            String id = session.optString("session_id");
            if (!id.isEmpty() && !id.equals(handledSession) && android.os.SystemClock.elapsedRealtime() >= retryOpenAfter) {
                if (!id.equals(invitationSession)) showInvitation(id);
            }
        }
    }

    private void showInvitation(String id) {
        invitationSession = id;
        questionPanel.removeAllViews();
        String invitation = "Hi，关于《" + MonitorService.meetingTitle + "》，我有一些问题，现在方便吗？";
        text(questionPanel, invitation, 21).setTypeface(null, Typeface.BOLD);
        button(questionPanel, "现在方便", () -> {
            if (!busy) {
                stopSpeech();
                openQuestions(id);
            }
        });
        button(questionPanel, "稍后", () -> {
            if (!busy) {
                stopSpeech();
                handledSession = id;
                invitationSession = "";
                questionPanel.removeAllViews();
                feedback.setText("问题已保留；方便时重新打开应用即可查看。");
            }
        });
        speechQueue.clear();
        speechQueue.add(invitation);
        playSpeech();
    }

    private void openQuestions(String id) {
        busy = true;
        MobileApi api = new MobileApi(settings);
        worker.execute(() -> {
            try {
                JSONArray pending = api.request(MobileApi.sessionPath(id, "open"), new JSONObject()).getJSONArray("questions");
                main.post(() -> {
                    busy = false;
                    if (!isDestroyed()) {
                        if (pending.length() == 0) {
                            handledSession = id;
                        } else {
                            showQuestions(id, pending);
                        }
                        getSystemService(NotificationManager.class).cancel(MonitorService.QUESTION_NOTIFICATION);
                    }
                });
            } catch (IOException | JSONException error) {
                requestFailed("打开问题失败，正在重试", error);
            }
        });
    }

    private void showQuestions(String id, JSONArray pending) {
        questionPanel.removeAllViews();
        answerFields.clear();
        voiceButtons.clear();
        invitationSession = "";
        questionSession = id;
        questions = pending;
        feedback.setText("");
        for (int index = 0; index < pending.length(); index++) {
            JSONObject question = pending.optJSONObject(index);
            text(questionPanel, question.optString("question"), 19).setTypeface(null, Typeface.BOLD);
            text(questionPanel, question.optString("reason"), 15);
            EditText answer = field(questionPanel, "输入你的答复", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            answer.setMinLines(2);
            answer.setFilters(new InputFilter[] { new InputFilter.LengthFilter(2000) });
            answerFields.add(answer);
            Button voice = button(questionPanel, "按住说话", () -> feedback.setText("请长按说话，松开后将识别文字填入回答框。"));
            voiceButtons.add(voice);
            voice.setOnLongClickListener(view -> {
                startVoice(answer, voice);
                return true;
            });
            voice.setOnTouchListener((view, event) -> {
                if (view == voiceButton && recognizer != null) {
                    if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                        voice.setText("正在识别…");
                        recognizer.stopListening();
                        main.removeCallbacks(voiceTimeout);
                        main.postDelayed(voiceTimeout, 15000);
                    } else if (event.getActionMasked() == MotionEvent.ACTION_CANCEL) {
                        cancelVoice();
                    }
                }
                return false;
            });
        }
        button(questionPanel, "重新朗读问题", this::readQuestions);
        submit = button(questionPanel, "提交答复", () -> submitAnswers(false));
        later = button(questionPanel, "稍后回答", () -> submitAnswers(true));
        readQuestions();
    }

    private void readQuestions() {
        if (voiceTarget != null) return;
        speechQueue.clear();
        for (int index = 0; index < questions.length(); index++) {
            speechQueue.add("第" + (index + 1) + "个问题。" + questions.optJSONObject(index).optString("question"));
        }
        playSpeech();
    }

    private void playSpeech() {
        if (!speechReady || !hasWindowFocus()) return;
        for (int index = 0; index < speechQueue.size(); index++) {
            speech.speak(speechQueue.get(index), index == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD,
                    null, "question-" + index);
        }
        speechQueue.clear();
    }

    private void stopSpeech() {
        speechQueue.clear();
        if (speech != null) speech.stop();
    }

    private void startVoice(EditText answer, Button button) {
        if (busy || voiceTarget != null) return;
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { Manifest.permission.RECORD_AUDIO }, 7);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            feedback.setText("手机未提供系统语音识别服务，可使用键盘输入。");
            return;
        }
        stopSpeech();
        voiceTarget = answer;
        voiceButton = button;
        answerBeforeVoice = answer.getText().toString();
        if (recognizer != null) recognizer.destroy();
        recognizer = SpeechRecognizer.createSpeechRecognizer(this);
        SpeechRecognizer currentRecognizer = recognizer;
        recognizer.setRecognitionListener(new RecognitionListener() {
            @Override public void onReadyForSpeech(Bundle data) {
                if (recognizer != currentRecognizer || voiceTarget == null) return;
                main.removeCallbacks(voiceTimeout);
                if (voiceButton != null) voiceButton.setText("正在听，松开结束");
                feedback.setText("请说话。");
            }
            @Override public void onBeginningOfSpeech() { }
            @Override public void onRmsChanged(float value) { }
            @Override public void onBufferReceived(byte[] data) { }
            @Override public void onEndOfSpeech() {
                if (recognizer != currentRecognizer || voiceTarget == null) return;
                if (voiceButton != null) voiceButton.setText("正在识别…");
                main.removeCallbacks(voiceTimeout);
                main.postDelayed(voiceTimeout, 15000);
            }
            @Override public void onError(int code) {
                if (recognizer != currentRecognizer || voiceTarget == null) return;
                cancelVoice();
                feedback.setText("系统语音识别未完成（" + code + "），可重试或使用键盘输入。");
            }
            @Override public void onResults(Bundle result) {
                if (recognizer != currentRecognizer || voiceTarget == null) return;
                ArrayList<String> values = result.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                if (voiceTarget != null && values != null && !values.isEmpty()) {
                    String prefix = answerBeforeVoice.isEmpty() ? "" : answerBeforeVoice + "\n";
                    voiceTarget.setText(prefix + values.get(0));
                    voiceTarget.setSelection(voiceTarget.length());
                    feedback.setText("语音已转为文字，请检查后提交。");
                } else {
                    feedback.setText("没有识别到文字，请重试。");
                }
                cancelVoice();
            }
            @Override public void onPartialResults(Bundle result) { }
            @Override public void onEvent(int type, Bundle data) { }
        });
        for (EditText field : answerFields) field.setEnabled(false);
        for (Button voice : voiceButtons) if (voice != button) voice.setEnabled(false);
        submit.setEnabled(false);
        later.setEnabled(false);
        button.setText("正在启动收音…");
        button.getParent().requestDisallowInterceptTouchEvent(true);
        feedback.setText("正在调用手机系统语音输入。");
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN");
        recognizer.startListening(intent);
        main.postDelayed(voiceTimeout, 15000);
    }

    private void cancelVoice() {
        main.removeCallbacks(voiceTimeout);
        if (voiceTarget == null) return;
        voiceTarget = null;
        if (recognizer != null) {
            SpeechRecognizer currentRecognizer = recognizer;
            recognizer = null;
            currentRecognizer.cancel();
            currentRecognizer.destroy();
        }
        voiceButton.setText("按住说话");
        voiceButton.getParent().requestDisallowInterceptTouchEvent(false);
        voiceButton = null;
        for (EditText field : answerFields) field.setEnabled(true);
        for (Button voice : voiceButtons) voice.setEnabled(true);
        submit.setEnabled(!busy);
        later.setEnabled(!busy);
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == 7) feedback.setText(results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED
                ? "麦克风已允许，请重新长按说话。" : "未允许麦克风，可继续使用键盘输入。");
    }

    private void submitAnswers(boolean defer) {
        stopSpeech();
        cancelVoice();
        JSONObject body = new JSONObject();
        JSONArray answers = new JSONArray();
        try {
            if (!defer) {
                for (int index = 0; index < answerFields.size(); index++) {
                    String answer = answerFields.get(index).getText().toString().trim();
                    if (!answer.isEmpty()) {
                        answers.put(new JSONObject().put("id", questions.getJSONObject(index).getInt("id")).put("answer", answer));
                    }
                }
                if (answers.length() == 0) {
                    feedback.setText("请至少回答一个问题");
                    return;
                }
            }
            body.put("action", defer ? "later" : "submit").put("answers", answers);
        } catch (JSONException error) {
            feedback.setText("问题数据无效，请重新打开应用");
            return;
        }
        busy = true;
        submit.setEnabled(false);
        later.setEnabled(false);
        String id = questionSession;
        MobileApi api = new MobileApi(settings);
        worker.execute(() -> {
            try {
                api.request(MobileApi.sessionPath(id, "clarifications"), body);
                main.post(() -> {
                    if (!isDestroyed()) {
                        busy = false;
                        handledSession = id;
                        questions = null;
                        answerFields.clear();
                        voiceButtons.clear();
                        questionPanel.removeAllViews();
                        feedback.setText(defer ? "已选择稍后回答" : "答复已保存，电脑正在继续处理");
                    }
                });
            } catch (IOException | JSONException error) {
                requestFailed("提交失败", error);
            }
        });
    }

    private void requestFailed(String message, Exception error) {
        main.post(() -> {
            busy = false;
            if (!isDestroyed()) {
                retryOpenAfter = android.os.SystemClock.elapsedRealtime() + 2000;
                feedback.setText(message + " · " + (error instanceof MobileApi.HttpError ? error.getMessage() : error.getClass().getSimpleName()));
                if (questions != null) {
                    submit.setEnabled(true);
                    later.setEnabled(true);
                }
            }
        });
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private TextView text(LinearLayout parent, String value, int size) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        add(parent, view);
        return view;
    }

    private EditText field(LinearLayout parent, String hint, int type) {
        EditText view = new EditText(this);
        view.setHint(hint);
        view.setInputType(type);
        add(parent, view);
        return view;
    }

    private Button button(LinearLayout parent, String label, Runnable action) {
        Button view = new Button(this);
        view.setText(label);
        view.setOnClickListener(button -> action.run());
        add(parent, view);
        return view;
    }

    private void add(LinearLayout parent, View view) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(8);
        parent.addView(view, layout);
    }
}
