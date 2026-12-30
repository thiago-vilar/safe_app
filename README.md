# Safe App 0.3 • Windows x64 e visualizador Android


## Versão 0.3 • Uso em casa

O Windows concentra os canais. O Android 8 ou mais recente funciona como monitor ao vivo na mesma rede, com um celular autorizado por vez. A câmera ou o NVR deve primeiro fornecer vídeo ao Windows. A versão Android ainda não abre câmeras diretamente, nem acessa gravações ou áudio. Não precisa receber senhas das câmeras.

1. No PC, adicione os canais. Escolha **Buscar câmera ou canal ONVIF** ou **Endereço direto** para colar a URL RTSP sobre TCP ou HTTP MJPEG documentada. Se a imagem só aparece no app proprietário, confirme se o fabricante libera vídeo local. A busca ONVIF sozinha não testa RTSP.
2. Quem possui um cofre privado compatível pode usar **Senhas locais**, importar o arquivo .safe e fornecer a chave uma vez. O Windows guarda uma cópia protegida pela conta local em %LOCALAPPDATA%\\SafeApp\\vault.dat. Escolha a entrada correta para cada aparelho. O app não experimenta combinações. Remover o cofre local não apaga senhas dos canais já cadastrados em devices.dat.
3. Escolha **Testar vídeo**, feche a prévia e salve. Confirme a imagem no mosaico. Se o NVR apenas recebe vídeo, cadastre cada câmera acessível diretamente.
4. No PC, abra **Celular**, selecione o IPv4 do PC na rede doméstica e clique em **Iniciar sessão**. Deixe a janela aberta. No celular conectado ao mesmo roteador, abra o Safe App, informe esse IP e toque em **Conectar**. Autorize no PC somente se as duas telas exibirem o mesmo código. O celular recebe todos os canais cadastrados no início da sessão.
5. Toque na imagem para alternar entre um canal e a lista. A prévia móvel usa JPEG até 640 px no lado maior e até 5 fps. Os vídeos gravados no computador mantêm a resolução recebida. Ao sair do app ou encerrar a sessão no PC, inicie outra sessão para reconectar.
6. Se não conectar, confirme IP, Wi-Fi sem isolamento e comunicação local TCP 48765. Não encaminhe essa porta para a internet. O modo é opcional, usa TLS com certificado temporário e exige conferência visual a cada sessão. Não compartilhe códigos. Recuse pedidos desconhecidos.

Testes da revisão em Linux com simuladores e Qt fora da tela. 17 aprovações e um teste exclusivo do Windows pendente. Assinatura do APK verificada. Não há validação física de Android, Windows, câmeras ou NVR nesta revisão.
Monitor local em português para acompanhar câmeras IP e canais de um gravador no mesmo painel. Esta versão prioriza vídeo. Não altera a configuração dos aparelhos nem formata discos.

## Abrir

- **Pacote portátil**. Extraia o ZIP inteiro para uma pasta curta, como C:\SafeApp. Abra **SafeApp.cmd** e deixe a janela do terminal aberta. O pacote inclui o interpretador Python e as bibliotecas. Não mova a pasta runtime separadamente.
- **Código do GitHub**. Use Code → Download ZIP, extraia e abra **Instalar.cmd** com Python 3.12 ou 3.13 x64 instalado. A primeira instalação precisa de internet. Nas próximas vezes use **SafeApp.cmd**.

## Primeira conexão

1. Conecte o PC e a câmera à mesma rede doméstica, sem isolamento de clientes. Mantenha a configuração inicial do aparelho pelo app de fábrica.
2. Abra **+ Adicionar → Buscar na rede**. A busca envia uma consulta multicast WS-Discovery e aguarda quatro segundos. Confira o IP no roteador ou no aplicativo da câmera. Só informe a conta local de vídeo ou ONVIF do dispositivo correto. Evite a senha da sua conta na nuvem.
3. Se a busca vier vazia, digite o IPv4 local e a porta ONVIF, por exemplo 192.168.1.20:80, ou a URL completa do serviço. O caminho padrão é /onvif/device_service. Use a porta indicada pelo fabricante. Confira a data e a hora do aparelho se o login falhar.
4. Clique em **Canais ao vivo**. Selecione o perfil, dê um nome, abra **Testar vídeo** e confira a imagem antes de clicar em **Salvar canal**. Para um mosaico mais leve, prefira o perfil secundário. O PC grava a mesma qualidade que recebe.
5. Se tiver a URL RTSP ou HTTP MJPEG fornecida pelo fabricante, cole-a em **Endereço do vídeo ao vivo** e salve sem consultar ONVIF. Digite usuário e senha nos campos separados. Use IPv4 local, sem domínio. Não publique URLs privadas, tokens ou senhas em issues.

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

Execute python -m unittest -v com as dependências instaladas ou runtime\python.exe -m unittest -v no pacote portátil. Os simuladores locais exercitam quatro fluxos, MKV, reprodução, SOAP e RTSP com horário. A validação de DPAPI requer Windows. O teste não acessa câmeras reais.

## Revisão 0.2

- Teste de imagem antes do cadastro, conferência de IPv4 entre ONVIF e vídeo e aviso ao alterar o IP do serviço.
- A tela de histórico consulta cartão ou NVR em uma janela própria, sem editar o canal. A pasta do PC é lida em segundo plano com páginas de 200 itens.
- Ajustes em perda de sinal, erros de autenticação e posição de reprodução. A visualização ampliada limpa a última imagem quando o canal é marcado como desconectado.
- Testes locais em Linux com Qt sem monitor. Dez passaram, um exclusivo do Windows foi pulado. Não houve validação com o ST-8177, Yoosee, V380, redes domésticas reais ou execução nativa no Windows. Confirme o funcionamento no seu equipamento antes de depender das gravações.
