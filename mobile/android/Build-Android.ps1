param(
    [string]$DevEcoJava = 'C:/Program Files/Huawei/DevEco Studio/tools/openjdk',
    [string]$AndroidTools = "$env:LOCALAPPDATA/Huawei/Sdk/hmscore/3.0.0_8/toolchains/install-assistant"
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$output = Join-Path $PSScriptRoot 'build'
$classes = Join-Path $output 'classes'
$platform = Join-Path $output 'android.jar'
$manifest = Join-Path $PSScriptRoot 'AndroidManifest.xml'
$resourceApk = Join-Path $output 'resources.apk'
$unsignedApk = Join-Path $output 'unsigned.apk'
$alignedApk = Join-Path $output 'aligned.apk'
$apk = Join-Path $output 'ideaagent-android.apk'
$keystore = Join-Path $output 'debug.p12'
$java = Join-Path $DevEcoJava 'bin/java.exe'

New-Item -ItemType Directory -Force $classes | Out-Null
Copy-Item -LiteralPath (Join-Path $AndroidTools 'lib/android.jar') -Destination $platform -Force
Get-ChildItem -LiteralPath $classes -Recurse -Filter '*.class' | Remove-Item
$sources = (Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -Filter '*.java').FullName
& "$DevEcoJava/bin/javac.exe" -source 8 -target 8 -encoding UTF-8 -classpath $platform -d $classes $sources
$classFiles = (Get-ChildItem -LiteralPath $classes -Recurse -Filter '*.class').FullName
& $java -cp "$AndroidTools/lib/d8.jar" com.android.tools.r8.D8 --min-api 26 --lib $platform --output $output $classFiles
# This bundled aapt2 predates <queries>; Android 12 accepts the packaged declaration.
& "$AndroidTools/aapt2.exe" link --warn-manifest-validation -I $platform --manifest $manifest -o $resourceApk
Copy-Item -LiteralPath $resourceApk -Destination $unsignedApk -Force
& "$DevEcoJava/bin/jar.exe" uf $unsignedApk -C $output classes.dex

& "$AndroidTools/zipalign.exe" -f 4 $unsignedApk $alignedApk
if (-not (Test-Path -LiteralPath $keystore)) {
    & "$DevEcoJava/bin/keytool.exe" -genkeypair -storetype PKCS12 -keystore $keystore -storepass android -alias ideaagent-debug `
        -dname 'CN=IdeaAgent Debug' -keyalg RSA -keysize 2048 -validity 10000
}
& $java -jar "$AndroidTools/lib/apksigner.jar" sign --ks $keystore --ks-pass pass:android --out $apk $alignedApk
& $java -jar "$AndroidTools/lib/apksigner.jar" verify $apk
Write-Output $apk
