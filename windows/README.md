# SafeCam • Windows x64 • atualização pelo aplicativo

Canal estável de atualização ativo para o SafeCam. O instalador antigo e o atualizador externo foram retirados após alertas de segurança. Não execute nenhum deles. Os arquivos Setup.cs e Update.cs são históricos e não entram no MSI.

## Mudança de nome e senhas

O SafeCam mantém a família MSI do Safe App e o diretório de dados anterior. Feche o aplicativo antes de atualizar. A troca de nome exige instalação manual do novo MSI. As versões anteriores verificam a identidade antiga. O catálogo fica em **Senhas**, no topo, e a seleção de conta em **Usar senha**. Apenas o Windows salva o catálogo em disco.

## Verificar uma câmera sem abrir o roteador

1. Confira o IP local no app da câmera. No Yoosee, procure o ID do dispositivo e a opção **Conexão NVR** em Configurações ou Mais. Quando disponível, ative-a e defina a senha de vídeo local.
2. Selecione o IP em **+ Câmeras**. Em um endereço não identificado, isso inicia um teste sem senha de RTSP (554) e de ONVIF (80 e 5000). Também é possível digitar o IP e clicar em **Testar IP**. Um IP na lista pode ser outro aparelho ou um registro antigo do Windows. Uma resposta de serviço não comprova a identidade nem garante vídeo.
3. Escolha **Yoosee** ou **V380**, confira o modo e informe a conta local apenas para a câmera identificada. Clique em **Conectar**. Para Yoosee, o vídeo RTSP usa /onvif1 ou, com vídeo leve, /onvif2. Há também a opção ONVIF 5000. Se não vier resposta, confira o IP atual, a rede e o suporte do modelo ao vídeo local. O acesso à nuvem no celular pode funcionar mesmo com o vídeo local desativado.
4. **Painel do roteador** é opcional. O SafeCam confere se existe resposta HTTPS ou HTTP antes de chamar o navegador, sem solicitar login. Se o painel só aceitar HTTP, evite enviar credenciais por esse canal. Para compartilhar uma janela já aberta, use **Capturar janela do PC**.

## Câmeras sem descoberta ONVIF

A versão de teste 0.7.0 oferece as opções abaixo. Os ensaios usaram respostas simuladas, H.264 gerado localmente, quadros Qt e leitura das gravações. Não houve validação em Windows com câmeras físicas. O MSI de teste não tem assinatura. Não contorne bloqueios do Windows.

### V380 local experimental

Na tela **+ Câmeras**, clique em **Buscar de novo**. A descoberta V380 usa um anúncio local separado do ONVIF, sem enviar senhas. Confira o ID no aplicativo do fabricante antes de conectar. Se a descoberta falhar, selecione **V380 • protocolo local (experimental)** e preencha o IP privado, ID numérico do aparelho e a conta local. Use uma senha exclusiva da câmera, em uma rede doméstica de confiança. Nunca use a senha do roteador, do Wi-Fi ou da conta na nuvem.

O protocolo legado aceita até 15 bytes de senha neste cliente. Não reduza a segurança de uma senha existente para se encaixar no limite. O cliente tenta um único usuário e senha, exige autenticação válida e recebe vídeo H.264. Firmwares e formatos diferentes podem não funcionar. Sem controle PTZ, áudio ou leitura de cartão por esse protocolo. O canal é salvo somente depois da primeira imagem. A implementação adapta o formato de mensagens de [prsyahmi/v380](https://github.com/prsyahmi/v380) com [licença MIT](../V380-LICENSE.txt).

### Yoosee e janelas de vídeo

Quando o aparelho oferecer Conexão NVR, use **Yoosee • ONVIF 5000** ou **Yoosee • RTSP**. Não há cliente P2P nativo Yoosee. Para câmeras que só exibem vídeo pelo fabricante, abra a transmissão em um cliente oficial compatível para PC ([V380](https://www.macro-video.com/en/support/support-download) ou [Yoosee](https://www.yoosee.co/)). Faça o login diretamente nele.

Em **+ Câmeras → Capturar janela do PC**, selecione a janela, confira **Ver prévia** e confirme a adição. A captura abrange tudo que aparecer nessa janela, inclusive notificações e menus. A sessão móvel, se autorizada, recebe todos os canais. Mantenha o cliente aberto, conectado e com o vídeo visível. Uma janela minimizada, protegida ou renderizada de forma incompatível pode resultar em imagem preta, parada ou indisponível. Uma janela com várias câmeras resulta em um único canal. Ao fechar o SafeCam, será necessário selecionar a janela novamente.

A gravação local é opcional. Para estes dois novos tipos de entrada, o programa recodifica a imagem em H.264 sem áudio e salva segmentos MKV no PC. O histórico local inclui essas gravações.

## Instalação gerenciada

O MSI usa ProgramFiles64Folder\\SafeCam e ALLUSERS=1. O Windows Installer controla os arquivos, os atalhos na área de trabalho e no menu Iniciar e a desinstalação. O aplicativo roda sem elevação. Os dados em %LOCALAPPDATA%\\SafeApp ficam separados por usuário. As cópias portáteis em Downloads ficam intactas.

A partir do SafeCam 0.7.0, **Atualizar** (Ctrl+U) consulta o canal estável no GitHub. A versão do código-fonte não é uma oferta de instalação. Não use o antigo atualizador externo.

O arquivo `instalar/versao.json` usa `status=released` para liberar a consulta do canal. O valor `available=false` com `msi_version=0.0.0` e sem tamanho ou hash indica canal vazio. O zero é reservado para que o cliente 0.7.0 encerre a consulta antes de qualquer download. Não crie uma release para essa versão. Com `available=true`, o canal aponta para um MSI publicado, com versão, tamanho e SHA-256 definidos pelo publicador. A partir da 0.7.1, o cliente também consulta o canal novamente depois do download e cancela se a oferta mudou.

Para interromper a distribuição, mude `status` para `suspended`. A ferramenta de publicação respeita a pausa. Para reabrir sem disponibilizar um pacote retirado, use o estado vazio. O cliente confere tamanho, hash, confiança do Windows, nome, família e versão do MSI. A confiança depende da segurança do repositório e do Windows. Não há fixação de certificado do editor.

O SafeCam fecha para o Windows Installer prosseguir. A gravação no computador para nesse momento. Reabra o programa pelo menu Iniciar após a instalação ou o cancelamento.

## Construção de teste

Na raiz do projeto com Python 3.11+, wixl 0.106 e msitools, use `python windows/build_msi.py /tmp/safe-deps`. A construção valida os hashes de packages.txt antes de extrair cada pacote e compara os arquivos do MSI extraído com os originais. Não empacota instaladores antigos, comandos de inicialização, arquivos do usuário ou ambientes locais.

## Antes de liberar

Validar a origem e a assinatura do MSI, analisar com o Defender atualizado e testar em Windows x64 limpo. Verificar instalação com UAC, abertura pelos dois atalhos como usuário comum, carregamento das câmeras e dos dados do mesmo usuário, reinicialização, atualização e desinstalação preservando os dados. Não desativar proteções.

## Publicação a partir do Windows do mantenedor

A ferramenta windows/publish_msi.py é exclusiva da manutenção. Ela não entra no MSI. Requer Python 3.11+, requests e GitHub CLI autenticado com permissão de publicação. O MSI deve vir do código revisado da versão a ser lançada. Confira o assinante antes da aprovação.

1. Use o MSI já assinado pelo serviço do projeto ou, com o certificado de assinatura de código no repositório do Windows e o SignTool do SDK no PATH, execute `python windows/publish_msi.py SafeCam-0.7.1-x64.msi --certificate IDENTIFICADOR_PUBLICO`. O resultado fica em signed. A chave privada permanece com o provedor. Nunca inclua segredos no Git.
2. Para conferir o MSI assinado e exibir o hash, execute `python windows/publish_msi.py signed/SafeCam-0.7.1-x64.msi`. Valide o pacote no Windows, inclusive o upgrade pelo botão da versão 0.7.0 e a análise pelo Defender.
3. Somente após a aprovação, execute `python windows/publish_msi.py signed/SafeCam-0.7.1-x64.msi --publish --approved-sha256 HASH_APROVADO`. A ferramenta publica o MSI no GitHub Releases ou reutiliza uma versão pública existente, baixa a cópia pelo mesmo caminho do aplicativo e verifica novamente assinatura, identidade, tamanho e hash antes de alterar o canal. Se a verificação pública falhar, o canal permanece inalterado. Confira e retire manualmente qualquer release defeituosa. Uma atualização concorrente no canal interrompe a gravação.
