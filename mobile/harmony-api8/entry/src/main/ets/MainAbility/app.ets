import hilog from '@ohos.hilog';

export default {
  onCreate() {
    hilog.info(0x0000, 'IdeaAgent', '%{public}s', 'Application onCreate');
  },
  onDestroy() {
    hilog.info(0x0000, 'IdeaAgent', '%{public}s', 'Application onDestroy');
  },
}
