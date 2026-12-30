# Safe App 0.4.1 • Windows e visualizador Android 0.3

**[Distribuição Windows suspensa por alerta de antivírus](instalar/README.md)**. Não execute o atualizador 0.4.1 nem o instalador 0.3.1.

![Barra do Safe App](instalar/barra.png)

## Primeira conexão

1. Abra o Safe App na mesma rede das câmeras. Sem canais cadastrados ele inicia a busca ONVIF automaticamente. Para adicionar outros aparelhos clique em **+ Câmeras**.
2. Selecione o dispositivo correto. A busca usa WS-Discovery e não envia senhas. Informe sua conta de vídeo local ou selecione uma senha pelo cofre. Clique em **Conectar e abrir canais**.
3. O app reúne perfis com o mesmo identificador de origem, testa até quatro canais em paralelo e salva os que fornecerem imagem. Alguns NVRs não disponibilizam os canais para outros aplicativos.
4. Se a lista ficar vazia, escolha **V380** ou **Yoosee**. Informe o IP local e os dados de vídeo. O app monta a URL RTSP. Para modelos com outro caminho ou porta, use **Configuração avançada**. Câmeras restritas à nuvem do fabricante não são compatíveis com esse modo.
5. A gravação no PC é opcional. As prévias e o histórico remoto dependem dos canais e serviços oferecidos pelo aparelho.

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
