# Safe App • Windows x64 • MSI de teste 0.5.2

Distribuição pública suspensa. O instalador antigo e o atualizador externo foram retirados após alertas de segurança. Não execute nenhum deles. Os arquivos Setup.cs e Update.cs são históricos e não entram no MSI.

## Instalação gerenciada

O MSI usa ProgramFiles64Folder\\Safe App e ALLUSERS=1. O Windows Installer controla os arquivos, os atalhos na área de trabalho e no menu Iniciar e a desinstalação. O aplicativo roda sem elevação. Os dados em %LOCALAPPDATA%\\SafeApp ficam separados por usuário. As cópias portáteis em Downloads ficam intactas.

A partir da 0.5.2, Atualizar (Ctrl+U) consulta o canal do Windows. As versões 0.5.0 e 0.5.1 apenas consultam o canal e precisam de uma instalação manual inicial. A distribuição automática segue pausada. O MSI de teste não é assinado.

Para liberar uma versão futura, assinar o MSI com Authenticode, validar a assinatura e testar no Windows. Publicar o arquivo SafeApp-X.Y.Z-x64.msi na release vX.Y.Z do repositório. Só após validação, definir no arquivo instalar/versao.json os campos status (released), msi_version (X.Y.Z), msi_size (tamanho em bytes) e msi_sha256 (hash hexadecimal minúsculo do arquivo assinado). Usar status suspended para pausar a distribuição. O cliente verifica tamanho, hash, confiança do Windows, nome, família e versão do MSI antes de solicitar a instalação interativa. A confiança depende da segurança do repositório e do Windows. Não há fixação de certificado do editor.

O Safe App fecha para o Windows Installer prosseguir. A gravação no computador para nesse momento. Reabra o programa pelo menu Iniciar após a instalação ou o cancelamento.

## Construção de teste

Na raiz do projeto com Python 3.11+, wixl 0.106 e msitools, use `python windows/build_msi.py /tmp/safe-deps`. A construção valida os hashes de packages.txt antes de extrair cada pacote e compara os arquivos do MSI extraído com os originais. Não empacota instaladores antigos, comandos de inicialização, arquivos do usuário ou ambientes locais.

## Antes de liberar

Validar a origem e a assinatura do MSI, analisar com o Defender atualizado e testar em Windows x64 limpo. Verificar instalação com UAC, abertura pelos dois atalhos como usuário comum, carregamento das câmeras e dos dados do mesmo usuário, reinicialização, atualização e desinstalação preservando os dados. Não desativar proteções.
