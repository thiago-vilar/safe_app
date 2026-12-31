# SafeCam

Monitor de câmeras locais para Windows e visualizador para Android. O repositório continua em `thiago-vilar/safe_app` para preservar as referências existentes. O canal de atualização do SafeCam para Windows está ativo. No SafeCam 0.7.0 ou superior, clique em **Atualizar** ou pressione **Ctrl+U**. A versão do código em desenvolvimento pode ser mais recente do que a versão assinada disponível. Consulte os [avisos sobre os instaladores antigos](instalar/README.md) e o [guia da versão de teste](windows/README.md).

## Primeira câmera

1. Abra **+ Câmeras** e selecione o IP correto ou informe o endereço exibido no aplicativo da câmera. A lista pode incluir outros aparelhos.
2. Escolha o modo de conexão. Para Yoosee ou V380, selecione a marca. Confirme que o modelo oferece o modo escolhido.
3. Use **Usar senha** para escolher uma entrada ou digite a senha local quando exigida. Clique em **Conectar**. Só serão adicionados canais que produzirem imagem.
4. O programa sugere um nome. Para alterá-lo, gravar no PC ou escolher vídeo leve quando disponível, abra **Mais opções**.

## Catálogo de senhas do Windows

Use **Senhas → + Nova senha**. Só a senha é obrigatória. Um apelido identifica a entrada e um usuário local opcional evita digitá-lo nas próximas conexões. Também é possível editar, excluir e importar um cofre .safe. O catálogo só preenche os campos após escolha explícita. O aplicativo não percorre a lista para tentar logins.

O catálogo usa a proteção de dados da conta do Windows em `%LOCALAPPDATA%\SafeApp\vault.dat`. A pasta original foi mantida por compatibilidade. Alterar uma entrada não altera as credenciais dos canais já salvos. Para atualizar um canal, use a configuração dele. Nunca publique senhas no repositório. Em outros sistemas, o catálogo existe só durante a sessão.

## Desenvolvimento

Com Git instalado, clone o projeto em uma pasta nova com `git clone https://github.com/thiago-vilar/safe_app.git SafeCam`. Na pasta do projeto, use Python 3.12 ou 3.13 x64 em um ambiente virtual. Instale as dependências de `requirements.txt` e execute `python main.py`. O código do visualizador está em [android](android/README.md). O APK 0.3 anterior ainda exibe o nome Safe App.

## Como usar cada origem

| Origem | Procedimento |
|---|---|
| Yoosee, V380, iCSee ou outra câmera | Procure a opção ONVIF, RTSP, NVR ou acesso local no app do fabricante. O suporte depende do modelo e do firmware. Use a conta local indicada pelo fabricante. |
| ST-8177 com SSD | Conecte a LAN do NVR ao roteador. Adicione o IP do NVR uma vez por canal, escolhendo perfis de câmeras diferentes. Alguns NVRs só recebem ONVIF e não publicam canais na rede. Nesse caso adicione cada câmera diretamente se ela estiver acessível. |
| Cartão ou SSD no aparelho | Abra Histórico → selecione um canal → Consultar cartão / NVR. Escolha a gravação e o horário local e clique em Reproduzir. Exige serviços ONVIF Recording e Replay e URI RTSP válida. |
| Cartão no leitor ou clipe já exportado | Histórico → Abrir arquivo do cartão. Prefira MP4 ou MKV. Se o Windows pedir formatação, cancele. Use o app de origem para exportar arquivos privados ou cifrados. |
| Gravação no computador | Clique em Gravar ou ative a opção no cadastro. Parar finaliza o segmento atual. Histórico → Atualizar permite filtrar, reproduzir e exportar os blocos finalizados. |

## Operação e limites

- O PC precisa ficar ligado, com o programa aberto, para gravar localmente. O SSD do NVR e os cartões continuam sob controle dos próprios aparelhos. Não é preciso ligar a gravação do PC para assistir ao vivo.
- Vídeo sem áudio. Sem nuvem, login P2P de fabricantes, PTZ ou acesso remoto pela internet. O modo Celular transmite somente na rede local. Não abra portas do roteador. RTSP e HTTP simples não cifram a transmissão. Use uma rede local confiável.
- A versão implementa ONVIF Media 1, RTSP sobre TCP e descoberta IPv4. Uma câmera exclusiva de nuvem ou em rede interna isolada pode ficar inacessível. A reprodução remota por horário é experimental. O gravador pode recusar a faixa de tempo, exigir outro método de autenticação ou ignorar o horário. Confira o carimbo de tempo da imagem. Não há varredura de senhas nem tentativa de contornar restrições.
- Duplo clique amplia o vídeo. Salvar imagem exporta PNG na resolução de prévia de até 1280 px de largura. O mosaico usa até 800 px e 8 fps por câmera. A ampliação usa até 1280 px e 15 fps. A gravação no PC copia o vídeo recebido, sem redimensionar, em MKV a partir do próximo quadro-chave. A duração dos blocos é de aproximadamente um minuto. O histórico lista apenas blocos fechados. Desligamentos abruptos podem deixar arquivos .part.
- A configuração fica em %LOCALAPPDATA%\SafeApp\devices.dat protegida com DPAPI da conta Windows. Os vídeos em %LOCALAPPDATA%\SafeApp\Videos são arquivos comuns sem criptografia própria. Remover um canal preserva os vídeos. Fora do Windows o cadastro dura apenas a sessão.
- Não há exclusão automática. Verifique o espaço em disco. Com menos de 2 GB livres, o programa interrompe a abertura de novos segmentos. Depois de liberar espaço, ative Gravar novamente. Quatro canais a 2 Mbps cada consomem aproximadamente 86,4 GB por dia.
- Para validar a instalação, grave dois minutos por canal, pare, abra o histórico e confira a imagem e a hora de cada câmera. Faça um teste de reconexão antes de depender das gravações.

## Testes

Execute python -m unittest -v com as dependências instaladas. Os simuladores locais exercitam quatro fluxos, MKV, reprodução, SOAP e RTSP com horário. A validação de DPAPI requer Windows. O teste não acessa câmeras reais.
