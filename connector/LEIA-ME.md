# Conector IQ Option

Programa que roda no **seu computador**, lê o saldo e o histórico da sua **conta real** e envia ao painel.

1. Instale o Python 3.11 ou mais novo, pelo instalador oficial de python.org. Ele é assinado; versões sem assinatura podem ser bloqueadas pelo Windows.
2. Extraia o .zip e abra a pasta. No Windows, clique na barra de endereço da pasta, digite `py iniciar.py` e tecle Enter. No macOS e Linux, use `python3 iniciar.py` no terminal. Os arquivos `iniciar.bat` e `iniciar.sh` fazem o mesmo.
3. Entre na IQ Option. O arquivo baixado já vem vinculado à sua conta do painel: não o compartilhe e abra-o em até 24 horas. Se ele pedir um código, gere um em **Conexões**.
4. Minimize. No Windows, ele continua na bandeja, ao lado do relógio; para encerrar, use **Sair** no menu do ícone. No mesmo menu, marque **Iniciar com o Windows** para ele abrir sozinho; depois disso, não mova a pasta.

O código só é pedido de novo se o vínculo for desfeito; o login, se a corretora encerrar a sessão. Nas próximas vezes ele abre direto na bandeja, e abrir duas vezes só mostra o que já está rodando.

**Segurança**
- A senha vai do seu computador direto para a IQ Option. Não é gravada nem enviada ao painel.
- O token do painel e a sessão da corretora ficam no cofre de credenciais do sistema.
- O conector só consulta: não abre, fecha ou altera operações, nem movimenta dinheiro.
- Contas demonstrativas e de torneio são ignoradas.

**Limites**: a IQ Option não oferece API oficial. O conector usa a mesma interface do site e pode parar
de funcionar se ela mudar. A corretora também pode bloquear ou suspender contas que usem integrações. Confira se os termos da corretora permitem esse uso na sua conta.
