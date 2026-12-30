# Safe App • Windows x64 • MSI de teste 0.5.0

Distribuição pública suspensa. O instalador antigo e o atualizador externo foram retirados após alertas de segurança. Não execute nenhum deles. Os arquivos Setup.cs e Update.cs são históricos e não entram no MSI.

## Instalação gerenciada

O MSI usa ProgramFiles64Folder\\Safe App e ALLUSERS=1. O Windows Installer controla os arquivos, os atalhos na área de trabalho e no menu Iniciar e a desinstalação. O aplicativo roda sem elevação. Os dados em %LOCALAPPDATA%\\SafeApp ficam separados por usuário. As cópias portáteis em Downloads ficam intactas.

A edição MSI usa managed.py no lugar do módulo de atualização portátil. Ctrl+U consulta o estado da distribuição, sem instalar versões nem modificar Program Files. A integração de atualização em um clique continua pendente.

## Construção de teste

Na raiz do projeto com Python 3.11+, wixl 0.106 e msitools, use `python windows/build_msi.py /tmp/safe-deps`. A construção valida os hashes de packages.txt antes de extrair cada pacote e compara os arquivos do MSI extraído com os originais. Não empacota instaladores antigos, comandos de inicialização, arquivos do usuário ou ambientes locais.

## Antes de liberar

Validar a origem e a assinatura do MSI, analisar com o Defender atualizado e testar em Windows x64 limpo. Verificar instalação com UAC, abertura pelos dois atalhos como usuário comum, carregamento das câmeras e dos dados do mesmo usuário, reinicialização, atualização e desinstalação preservando os dados. Não desativar proteções.
