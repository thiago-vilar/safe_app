# Instalador gráfico 0.3.1

O executável contém apenas o programa, o verificador e a tabela de URLs, tamanhos e hashes SHA-256. Os pacotes são do Python.org e de files.pythonhosted.org. A extração é local. O instalador não chama venv, ensurepip ou pip. Somente após testar os módulos na máquina de destino ele move a pasta para app031 e cria o atalho.

Para compilar na raiz do repositório com Mono 6.12 e zip, remova qualquer arquivo intermediário antigo com o nome source.zip antes de iniciar.

```sh
zip -j source.zip main.py devices.py video.py mobile.py storage.py windows/verificar.py
mcs -platform:x64 -optimize+ -target:winexe -r:System.IO.Compression -r:System.Windows.Forms -r:System.Drawing -r:Microsoft.CSharp -resource:windows/packages.txt,packages -resource:source.zip,safe -out:instalar/SafeApp-Windows.exe windows/Setup.cs
```

Para o ensaio offline, compile com -define:CHECK e -target:exe e passe como argumentos uma pasta nova de destino e o diretório dos pacotes com os nomes originais. Esse ensaio cobre a integridade e a extração. A interface, o atalho e a execução de verificar.py exigem Windows.
