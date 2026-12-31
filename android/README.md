# Android • SafeCam 0.4

Visualizador Wi-Fi local para Android 8+, sem dependência de bibliotecas de terceiros. Use com a versão 0.7.0 do desktop. A única permissão declarada é INTERNET para comunicação TCP na rede local. O aparelho salva apenas o último endereço do PC. As imagens ficam em memória.

Para recompilar a partir desta pasta, instale JDK 17, Android SDK Platform 35 e Build Tools 35.0.0. Disponibilize as ferramentas no PATH e ajuste ANDROID_HOME e KEYSTORE. Use uma chave de assinatura própria, fora do repositório.

```sh
mkdir -p classes dex
lib="$ANDROID_HOME/platforms/android-35/android.jar"
javac -source 8 -target 8 -encoding UTF-8 -classpath "$lib" -d classes Monitor.java
d8 --lib "$lib" --min-api 26 --output dex classes/br/app/safelocal/*.class
aapt2 link -o raw.apk -I "$lib" --manifest AndroidManifest.xml
(cd dex && zip ../raw.apk classes.dex)
zipalign -f 4 raw.apk aligned.apk
apksigner sign --ks "$KEYSTORE" --out SafeCam.apk aligned.apk
apksigner verify --verbose SafeCam.apk
```
