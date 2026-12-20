
import http from '@ohos.net.http';
import fetch from '@system.fetch';
import notification from '@ohos.notification';
import featureAbility from '@ohos.ability.featureAbility';
import { monitorState } from '../../monitorState';

const BUNDLE_NAME = 'com.zheyang.ideaagent.imu8';
const SERVICE_ABILITY = 'com.zheyang.ideaagent.imu8.ImuServiceAbility';

@Entry
@Component
struct Index {
  @State serverUrl: string = '';
  @State token: string = '';
  @State useGyroscope: boolean = false;
  @State status: string = '输入电脑地址和令牌后连接，自动等待会议问题';
  @State pendingQuestions: number = 0;
  @State running: boolean = false;
  @State sessionId: string = '';
  @State activity: string = '等待监听';
  @State questions: Array<any> = [];
  @State answers: Array<string> = [];
  private pollTimer: number = -1;
  private polling: boolean = false;
  private visible: boolean = true;

  private normalizeServer(): string {
    let value = this.serverUrl.trim();
    return value.endsWith('/') ? value.substring(0, value.length - 1) : value;
  }

  private errorText(error): string {
    let detail = error.message || error;
    return `${error.code || ''} ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`.trim();
  }

  private async requestJson(path: string, method: http.RequestMethod, body: Object = null): Promise<any> {
    return new Promise((resolve, reject) => {
      fetch.fetch({
        url: `${this.normalizeServer()}${path}`,
        method: method,
        header: {
          'content-type': 'application/json',
          'x-physio-token': this.token.trim()
        },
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
        fail: (data, code) => reject({ code: code, message: data })
      });
    });
  }

  private validSettings(): boolean {
    if (!this.normalizeServer().startsWith('http://')) {
      this.status = `电脑地址未识别：${JSON.stringify(this.serverUrl)}；请使用 http:// 开头的地址`;
      return false;
    }
    if (this.token.trim().length === 0) {
      this.status = '令牌为空，请重新填写 PHYSIO_TOKEN';
      return false;
    }
    return true;
  }

  private async checkStatus(): Promise<void> {
    if (!this.validSettings()) {
      return;
    }
    try {
      let response = await this.requestJson('/api/idea-agent/mobile/status', http.RequestMethod.GET);
      this.pendingQuestions = response.pending_questions || 0;
      if (!this.running) {
        await this.start();
      }

    } catch (error) {
      this.status = `连接失败：${this.errorText(error)}`;
    }
  }

  private startPolling(): void {
    if (this.pollTimer >= 0) {
      clearInterval(this.pollTimer);
    }
    this.pollTimer = setInterval(() => this.pollSession(), 1000);
  }

  private stopPolling(): void {
    if (this.pollTimer >= 0) {
      clearInterval(this.pollTimer);
      this.pollTimer = -1;
    }
  }

  private async start(): Promise<void> {
    if (!this.validSettings()) {
      return;
    }
    try {
      try {
        await notification.requestEnableNotification();
      } catch (error) {
        if (this.errorText(error).indexOf('requestEnableNotification function is not supported currently') < 0) {
          throw error;
        }
      }
      let state = await monitorState();
      state.putSync('serverUrl', this.normalizeServer());
      state.putSync('token', this.token.trim());
      state.putSync('useGyroscope', this.useGyroscope);
      state.putSync('enabled', true);
      state.flushSync();
      await featureAbility.startAbility({
        want: { bundleName: BUNDLE_NAME, abilityName: SERVICE_ABILITY }
      });
      this.running = true;
      this.questions = [];
      this.answers = [];
      this.activity = '正在等待步行 → 静止';
      this.status = '已启用自动监听，等待会议问题';
      this.startPolling();
    } catch (error) {
      this.running = false;
      let state = await monitorState();
      state.putSync('enabled', false);
      state.flushSync();
      this.status = `启动失败：${this.errorText(error)}`;
    }
  }

  private async stop(): Promise<void> {
    this.running = false;
    this.stopPolling();
    try {
      let state = await monitorState();
      state.putSync('enabled', false);
      state.flushSync();
      if (this.sessionId.length > 0) {
        await this.requestJson(
          `/api/idea-agent/mobile/session/${this.sessionId}/stop`, http.RequestMethod.POST, {}
        );
      }
      this.status = '监听已停止';
      this.activity = '等待监听';
    } catch (error) {
      this.status = `停止失败：${this.errorText(error)}`;
    }
  }

  private async pollSession(): Promise<void> {
    if (this.polling) {
      return;
    }
    this.polling = true;
    try {
      let state = await monitorState();
      this.status = `${state.getSync('status', this.status)}`;
      this.sessionId = `${state.getSync('sessionId', '')}`;
      if (this.sessionId.length === 0) {
        let current = await this.requestJson('/api/idea-agent/mobile/status', http.RequestMethod.GET);
        if (!current.session || !current.session.prompt_ready) {
          return;
        }
        this.sessionId = current.session.session_id;
      }
      let response = await this.requestJson(
        `/api/idea-agent/mobile/session/${this.sessionId}`,
        http.RequestMethod.GET
      );
      if (response.last_seq >= 0 && response.active === true) {
        this.status = this.useGyroscope ? '正在采集六通道 IMU' : '正在采集三轴加速度';
      }
      if (response.inference) {
        let label = response.inference.activity === 'walking' ? '步行'
          : (response.inference.activity === 'still' ? '静止' : '不确定');
        this.activity = `${label} · 步行 ${(response.inference.walking_probability * 100).toFixed(0)}% · 静止 ${(response.inference.still_probability * 100).toFixed(0)}%`;
      }
      if (response.prompt_ready === true && this.visible) {
        await this.openQuestions();
      }

    } catch (error) {
      this.status = `状态更新失败：${this.errorText(error)}`;
    } finally {
      this.polling = false;
    }
  }

  private async openQuestions(): Promise<void> {
    try {
      let response = await this.requestJson(
        `/api/idea-agent/mobile/session/${this.sessionId}/open`,
        http.RequestMethod.POST,
        {}
      );
      this.questions = response.questions || [];
      this.answers = this.questions.map(() => '');
      this.stopPolling();
      this.status = `请确认下面 ${this.questions.length} 个问题`;
      this.activity = '已检测到步行 → 静止';
    } catch (error) {
      this.running = false;
      this.stopPolling();
      this.status = `问题已更新或无法打开：${this.errorText(error)}`;
    }
  }

  private async submit(later: boolean): Promise<void> {
    let submitted: Array<any> = [];
    if (!later) {
      this.questions.forEach((question, index) => {
        let answer = (this.answers[index] || '').trim();
        if (answer.length > 0) {
          submitted.push({ id: question.id, answer: answer });
        }
      });
      if (submitted.length === 0) {
        this.status = '请至少回答一个问题';
        return;
      }
    }
    try {
      let response = await this.requestJson(
        `/api/idea-agent/mobile/session/${this.sessionId}/clarifications`,
        http.RequestMethod.POST,
        { action: later ? 'later' : 'submit', answers: submitted }
      );
      this.questions = [];
      this.answers = [];
      this.pendingQuestions = response.pending_questions || 0;
      this.status = later ? '已选择稍后回答，继续自动等待走停时机' : '答复已提交，电脑正在继续处理';
      this.activity = '本次交互已完成';
      this.startPolling();
    } catch (error) {
      this.status = `提交失败：${this.errorText(error)}`;
    }
  }

  async onPageShow(): Promise<void> {
    this.visible = true;
    let state = await monitorState();
    this.serverUrl = `${state.getSync('serverUrl', this.serverUrl)}`;
    this.token = `${state.getSync('token', this.token)}`;
    this.useGyroscope = state.getSync('useGyroscope', false) === true;
    this.running = state.getSync('enabled', false) === true;
    if (this.running && this.questions.length === 0) {
      await featureAbility.startAbility({
        want: { bundleName: BUNDLE_NAME, abilityName: SERVICE_ABILITY }
      });
      this.startPolling();
      await this.pollSession();
    }
  }

  aboutToDisappear(): void {
    this.visible = false;
    this.stopPolling();
  }

  onPageHide(): void {
    this.visible = false;
    this.stopPolling();
  }

  build() {
    Scroll() {
      Column({ space: 16 }) {
        Text('IdeaAgent 运动触发').fontSize(26).fontWeight(FontWeight.Bold)
        Text('手机采集 IMU，电脑运行 TinyML-HAR').fontSize(15).fontColor('#666666')

        TextInput({ placeholder: '电脑地址，例如 http://192.168.1.8:4344', text: this.serverUrl })
          .onChange((value: string) => {
            this.serverUrl = value;
            console.info(`IdeaAgent address changed: ${JSON.stringify(value)}`);
          })
          .onPaste((value: string) => {
            this.serverUrl = value.trim();
          })
        TextInput({ placeholder: '.env 中的 PHYSIO_TOKEN', text: this.token })
          .type(InputType.Password)
          .onChange((value: string) => {
            this.token = value;
          })
          .onPaste((value: string) => {
            this.token = value.trim();
          })

        Row({ space: 12 }) {
          Text('同时采集陀螺仪（六通道）').fontSize(16).layoutWeight(1)
          Toggle({ type: ToggleType.Switch, isOn: this.useGyroscope })
            .onChange((value: boolean) => this.useGyroscope = value)
        }.width('100%')

        Row({ space: 12 }) {
          Button('连接并自动监听').onClick(() => this.checkStatus())
          Button(this.running ? '停止监听' : '启用自动监听')
            .enabled(this.questions.length === 0)
            .onClick(() => this.running ? this.stop() : this.start())
        }

        Column({ space: 8 }) {
          Text(this.status).fontSize(17)
          Text(this.activity).fontSize(15).fontColor('#4169E1')
        }
        .alignItems(HorizontalAlign.Start)
        .padding(16)
        .backgroundColor('#F5F7FB')
        .borderRadius(12)
        .width('100%')

        ForEach(this.questions, (question, index) => {
          Column({ space: 8 }) {
            Text(question.question).fontSize(18).fontWeight(FontWeight.Medium)
            Text(question.reason).fontSize(14).fontColor('#666666')
            TextArea({ placeholder: '输入你的答复', text: this.answers[index] || '' })
              .onChange((value: string) => {
                let next = this.answers.slice();
                next[index] = value;
                this.answers = next;
              })
          }
          .alignItems(HorizontalAlign.Start)
          .padding(16)
          .border({ width: 1, color: '#D9DFEA' })
          .borderRadius(12)
          .width('100%')
        }, question => `${question.id}`)

        if (this.questions.length > 0) {
          Row({ space: 12 }) {
            Button('提交答复').onClick(() => this.submit(false))
            Button('稍后回答').onClick(() => this.submit(true))
          }
        }

        Text('连接后，有待确认问题便自动采集，走停后提醒。监听无时长上限，可手动停止。')
          .fontSize(13)
          .fontColor('#777777')
      }
      .alignItems(HorizontalAlign.Start)
      .padding(24)
      .width('100%')
    }
    .width('100%')
    .height('100%')
  }
}
