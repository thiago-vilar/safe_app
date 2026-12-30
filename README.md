# Safe App 0.2 • Windows x64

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
| Cartão ou SSD no aparelho | Em Configurar → Cartão / NVR consulte as gravações, escolha uma entrada e o horário local e clique em Reproduzir. Também disponível por Histórico → selecionar canal → Consultar cartão / NVR. Exige serviços ONVIF Recording e Replay e URI RTSP válida. |
| Cartão no leitor ou clipe já exportado | Histórico → Abrir arquivo do cartão. Prefira MP4 ou MKV. Se o Windows pedir formatação, cancele. Use o app de origem para exportar arquivos privados ou cifrados. |
| Gravação no computador | Clique em Gravar ou ative a opção no cadastro. Parar finaliza o segmento atual. Histórico → Atualizar permite filtrar, reproduzir e exportar os blocos finalizados. |

## Operação e limites

- O PC precisa ficar ligado, com o programa aberto, para gravar localmente. O SSD do NVR e os cartões continuam sob controle dos próprios aparelhos. Não é preciso ligar a gravação do PC para assistir ao vivo.
- Vídeo sem áudio. Sem nuvem, login P2P de fabricantes, PTZ ou acesso remoto pela internet. Não abra portas do roteador. RTSP e HTTP simples não cifram a transmissão. Use uma rede local confiável.
- A versão implementa ONVIF Media 1, RTSP sobre TCP e descoberta IPv4. Uma câmera exclusiva de nuvem ou em rede interna isolada pode ficar inacessível. A reprodução remota por horário é experimental. O gravador pode recusar a faixa de tempo, exigir outro método de autenticação ou ignorar o horário. Confira o carimbo de tempo da imagem. Não há varredura de senhas nem tentativa de contornar restrições.
- Duplo clique amplia o vídeo. Salvar imagem exporta PNG na resolução de prévia de até 1280 px de largura. A prévia usa até cerca de 15 fps. A gravação no PC copia o vídeo recebido, sem redimensionar, em MKV a partir do próximo quadro-chave. A duração dos blocos é de aproximadamente um minuto. O histórico lista apenas blocos fechados. Desligamentos abruptos podem deixar arquivos .part.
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
