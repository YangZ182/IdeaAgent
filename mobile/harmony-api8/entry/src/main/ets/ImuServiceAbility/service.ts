import sensor from '@ohos.sensor';
import http from '@ohos.net.http';
import fetch from '@system.fetch';
import { monitorState } from '../monitorState';
import notification from '@ohos.notification';
import wantAgent from '@ohos.wantAgent';
import particleAbility from '@ohos.ability.particleAbility';
import featureAbility from '@ohos.ability.featureAbility';
import backgroundTaskManager from '@ohos.backgroundTaskManager';

const BUNDLE_NAME = 'com.zheyang.ideaagent.imu8';
const MAIN_ABILITY = 'com.zheyang.ideaagent.imu8.MainAbility';
const SAMPLE_INTERVAL_NS = 20000000;
const FLUSH_INTERVAL_MS = 500;
const MAX_BUFFERED_SAMPLES = 128;

let running: boolean = false;
let monitoring: boolean = false;
let ticking: boolean = false;
let lastStatusCheck: number = 0;
let promptedSession: string = '';
let sending: boolean = false;
let serverUrl: string = '';
let token: string = '';
let sessionId: string = '';
let useGyroscope: boolean = false;
let sequence: number = 0;
let flushTimer: number = -1;
let samples: Array<Object> = [];
let latestGyroscope: Object = null;
let launchAgent: any = null;

function errorText(error): string {
  let detail = error.message || error;
  return `${error.code || ''} ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`.trim();
}

function normalizeServer(value: string): string {
  return value.endsWith('/') ? value.substring(0, value.length - 1) : value;
}

async function createLaunchAgent(): Promise<any> {
  return wantAgent.getWantAgent({
    wants: [{
      bundleName: BUNDLE_NAME,
      abilityName: MAIN_ABILITY,
      parameters: { fromHarNotification: true }
    }],
    operationType: wantAgent.OperationType.START_ABILITY,
    requestCode: 1002,
    wantAgentFlags: [wantAgent.WantAgentFlags.UPDATE_PRESENT_FLAG]
  });
}

async function requestJson(path: string, method: http.RequestMethod, body: Object = null): Promise<any> {
  return new Promise((resolve, reject) => {
    fetch.fetch({
      url: `${serverUrl}${path}`,
      method: method,
      header: { 'content-type': 'application/json', 'x-physio-token': token },
      data: body === null ? undefined : JSON.stringify(body),
      responseType: 'text',
      success: (response) => {
        if (response.code < 200 || response.code >= 300) {
          reject(new Error(`HTTP ${response.code}`));
          return;
        }
        try {
          resolve(typeof response.data === 'string' ? JSON.parse(response.data) : response.data);
        } catch (error) {
          reject(error);
        }
      },
      fail: (data, code) => reject(new Error(`${code} ${JSON.stringify(data)}`))
    });
  });
}

async function publishPrompt(): Promise<void> {
  if (launchAgent === null) {
    launchAgent = await createLaunchAgent();
  }
  await notification.publish({
    id: 1002,
    slotType: notification.SlotType.SOCIAL_COMMUNICATION,
    tapDismissed: true,
    content: {
      contentType: notification.ContentType.NOTIFICATION_CONTENT_BASIC_TEXT,
      normal: {
        title: 'IdeaAgent 有问题想确认',
        text: '检测到你已停下，点此查看待确认问题。'
      }
    },
    wantAgent: launchAgent
  });
}

async function stopCollection(notifyServer: boolean): Promise<void> {
  if (!running && flushTimer < 0 && (!notifyServer || sessionId.length === 0)) {
    return;
  }
  running = false;
  sensor.off(sensor.SensorType.SENSOR_TYPE_ID_ACCELEROMETER);
  if (useGyroscope) {
    sensor.off(sensor.SensorType.SENSOR_TYPE_ID_GYROSCOPE);
  }
  if (notifyServer && sessionId.length > 0) {
    try {
      await requestJson(`/api/idea-agent/mobile/session/${sessionId}/stop`, http.RequestMethod.POST, {});
    } catch (error) {
      console.warn(`Cannot stop server session: ${errorText(error)}`);
    }
  }

}

async function sendBatch(): Promise<void> {
  if (!running || sending || samples.length === 0) {
    return;
  }
  sending = true;
  let batch = samples.splice(0, Math.min(samples.length, 64));
  try {
    let response = await requestJson(
      `/api/idea-agent/mobile/session/${sessionId}/samples`,
      http.RequestMethod.POST,
      { seq: sequence, samples: batch }
    );
    sequence = response.last_seq + 1;
    if (response.prompt_ready === true) {
      if (promptedSession !== sessionId) {
        await publishPrompt();
        promptedSession = sessionId;
      }
      await stopCollection(false);
    } else if (response.stop === true) {
      await stopCollection(false);
    }
  } catch (error) {
    samples = batch.concat(samples).slice(-MAX_BUFFERED_SAMPLES);
    let detail = errorText(error);
    console.warn(`IMU upload failed: ${detail}`);
    if (detail.indexOf('HTTP 403') >= 0 || detail.indexOf('HTTP 404') >= 0 || detail.indexOf('HTTP 409') >= 0) {
      await stopCollection(false);

    }
  } finally {
    sending = false;
  }
}

async function startCollection(nextSequence: number): Promise<void> {
  if (running) {
    return;
  }
  sequence = nextSequence;
  samples = [];
  latestGyroscope = null;
  if (useGyroscope) {
    sensor.on(
      sensor.SensorType.SENSOR_TYPE_ID_GYROSCOPE,
      (data: sensor.GyroscopeResponse) => {
        latestGyroscope = {
          gx: data.x,
          gy: data.y,
          gz: data.z,
          gyro_timestamp: Math.floor(data.timestamp / 1000000)
        };
      },
      { interval: SAMPLE_INTERVAL_NS }
    );
  }
  sensor.on(
    sensor.SensorType.SENSOR_TYPE_ID_ACCELEROMETER,
    (data: sensor.AccelerometerResponse) => {
      let sample = {
        timestamp: Math.floor(data.timestamp / 1000000),
        ax: data.x,
        ay: data.y,
        az: data.z
      };
      if (useGyroscope && latestGyroscope !== null) {
        sample = Object.assign(sample, latestGyroscope);
      }
      samples.push(sample);
      if (sequence === 0 && samples.length === 1) {
        console.info('IdeaAgent first accelerometer sample received');
      }
      if (samples.length > MAX_BUFFERED_SAMPLES) {
        samples.shift();
      }
    },
    { interval: SAMPLE_INTERVAL_NS }
  );
  running = true;
  console.info(`IdeaAgent collection started for ${sessionId}`);
}

async function setStatus(message: string): Promise<void> {
  let state = await monitorState();
  state.putSync('status', message);
  state.putSync('sessionId', sessionId);
  state.flushSync();
}

async function tick(): Promise<void> {
  if (ticking || !monitoring) {
    return;
  }
  ticking = true;
  try {
    let state = await monitorState();
    if (state.getSync('enabled', false) !== true) {
      monitoring = false;
      clearInterval(flushTimer);
      flushTimer = -1;
      await stopCollection(true);
      await backgroundTaskManager.stopBackgroundRunning(featureAbility.getContext());
      await particleAbility.terminateSelf();
      return;
    }
    if (running) {
      await sendBatch();
    }
    if (Date.now() - lastStatusCheck < 2000) {
      return;
    }
    lastStatusCheck = Date.now();
    let pending = await requestJson('/api/idea-agent/mobile/status', http.RequestMethod.GET);
    if (pending.can_start !== true) {
      await stopCollection(true);
      if (!pending.questions || pending.questions.length === 0) {
        sessionId = '';
      }
      await setStatus('已连接，等待会议产生待确认问题');
      return;
    }
    if (!running) {
      let session = await requestJson('/api/idea-agent/mobile/session/start', http.RequestMethod.POST, {});
      sessionId = session.session_id;
      await setStatus('正在启动采集，等待首批样本上传');
      if (session.prompt_ready === true) {
        if (promptedSession !== sessionId) {
          await publishPrompt();
          promptedSession = sessionId;
        }
        return;
      }
      await startCollection(session.last_seq + 1);
    }
  } catch (error) {
    console.warn(`IdeaAgent monitoring failed: ${errorText(error)}`);
    await setStatus(`监听连接失败：${errorText(error)}`);
  } finally {
    ticking = false;
  }
}

async function startMonitoring(): Promise<void> {
  if (monitoring) {
    return;
  }
  let state = await monitorState();
  if (state.getSync('enabled', false) !== true) {
    return;
  }
  serverUrl = normalizeServer(`${state.getSync('serverUrl', '')}`);
  token = `${state.getSync('token', '')}`;
  useGyroscope = state.getSync('useGyroscope', false) === true;
  if (!serverUrl.startsWith('http://') || token.length === 0) {
    throw new Error('请先在 App 配置电脑地址和令牌');
  }
  launchAgent = await createLaunchAgent();
  await notification.addSlot(notification.SlotType.SOCIAL_COMMUNICATION);
  await backgroundTaskManager.startBackgroundRunning(
    featureAbility.getContext(), backgroundTaskManager.BackgroundMode.DATA_TRANSFER, launchAgent
  );
  monitoring = true;
  console.info('IdeaAgent background watcher started');
  await setStatus('已连接，等待会议产生待确认问题');
  flushTimer = setInterval(tick, FLUSH_INTERVAL_MS);
  await tick();
}

export default {
  onStart() {
    console.info('IdeaAgent IMU service created');
  },

  onCommand() {
    startMonitoring().catch(async (error) => {
      await setStatus(`后台启动失败：${errorText(error)}`);
      console.error(`Cannot start IMU service: ${errorText(error)}`);
    });
  },

  onStop() {
    monitoring = false;
    if (flushTimer >= 0) {
      clearInterval(flushTimer);
      flushTimer = -1;
    }
    stopCollection(true);
  }
};
