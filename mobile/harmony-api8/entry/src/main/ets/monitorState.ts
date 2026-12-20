import storage from '@ohos.data.storage';
import featureAbility from '@ohos.ability.featureAbility';

// The page and Service Ability share application-private configuration.
export async function monitorState(): Promise<storage.Storage> {
  let directory = await featureAbility.getContext().getApplicationContext().getFilesDir();
  let path = `${directory}/imu-monitor`;
  storage.removeStorageFromCacheSync(path);
  return storage.getStorageSync(path);
}
