# Aplicativo para Windows

Uma janela com o painel publicado e o conector rodando junto, na bandeja. As contas e os dados são os mesmos da versão web, porque o aplicativo abre o próprio site e envia as operações para ele.

## Por que não Tauri

O Tauri usa o WebView2 do Windows, e este aplicativo também: o tamanho da parte visual é igual. A diferença está no resto.

| | Tauri | Escolhido |
|---|---|---|
| Conector já validado com a conta real | Reescrever em Rust ou embutir o Python do mesmo jeito | Entra como está |
| Programa principal | `.exe` novo, sem assinatura | `pythonw.exe` oficial, assinado pela Python Software Foundation |
| Instalador | Sem assinatura | Sem assinatura |
| Tamanho | Python mais o programa em Rust | 15 MB para baixar |

## Segurança

- A senha da IQ Option é digitada numa janela local, separada da página do painel, e vai direto para a corretora. Não é guardada.
- O token do painel e a sessão da corretora ficam no Gerenciador de Credenciais do Windows, nos mesmos registros do conector avulso.
- A página do painel só consegue pedir duas coisas ao aplicativo: se há vínculo e para abrir a conexão.
- Só um conector sincroniza por vez, seja o aplicativo ou o avulso.

## Atualizações

O aplicativo consulta `/app/versao.json` ao abrir e a cada 12 horas, avisa e só instala depois do clique. O arquivo vem do próprio painel, por HTTPS, e é conferido por tamanho e SHA-256. Essa conferência protege contra download corrompido, não contra alguém que controle o site: para isso é preciso assinatura digital.

Para lançar uma versão, aumente `desktop/painel_desktop/versao.txt`, descreva-a no `CHANGELOG.md` e, com o CI verde no `main`, rode o fluxo **Release** no GitHub Actions. Ele monta, confere, cria a versão no GitHub e pede a publicação do site.

## Assinatura digital

O instalador não é assinado. Efeitos:

- **SmartScreen:** avisa “O Windows protegeu o computador”. Dá para continuar em Mais informações.
- **Controle Inteligente de Aplicativos ligado:** bloqueia, sem opção de continuar. Foi confirmado em 20/12/2026, com a versão 1.0.0. As atualizações sofrem o mesmo bloqueio.

Caminhos, conferidos em dezembro de 2026:

| Opção | Custo | Observação |
|---|---|---|
| SignPath Foundation | Grátis | Só para código aberto. Pede provas de uso do projeto; a aprovação é deles. Veja [CODE_SIGNING.md](CODE_SIGNING.md) |
| Microsoft Store (MSIX) | Sem taxa de cadastro | A loja assina. Exige outro empacotamento e aprovação |
| Certificado de uma autoridade reconhecida | Pago, por ano | O SmartScreen ainda avisa até ganhar reputação, mesmo com EV |
| Microsoft Artifact Signing | A partir de US$ 9,99 por mês | Não disponível para o Brasil |
| Certificado próprio (autoassinado) | Grátis | Não adianta: o Windows trata como sem assinatura |

## Desinstalação

Em Configurações > Aplicativos instalados. Ela pergunta se deve apagar os acessos salvos, que são os mesmos do conector avulso. Os dados do painel online não mudam.
