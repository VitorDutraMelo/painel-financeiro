# Conector IQ Option

Programa que roda no **seu computador**, lê o saldo e o histórico da sua **conta real** e envia ao painel.

1. Instale o Python 3.11 ou mais novo (python.org). No Windows, marque "Add python.exe to PATH".
2. Extraia o .zip e abra `iniciar.bat` (Windows) ou `sh iniciar.sh` (macOS/Linux).
3. Digite o código de pareamento gerado no painel e entre na IQ Option.

**Segurança**
- A senha vai do seu computador direto para a IQ Option. Não é gravada nem enviada ao painel.
- O token do painel e a sessão da corretora ficam no cofre de credenciais do sistema.
- O conector só consulta: não abre, fecha ou altera operações, nem movimenta dinheiro.
- Contas demonstrativas e de torneio são ignoradas.

**Limites**: a IQ Option não oferece API oficial. O conector usa a mesma interface do site e pode parar
de funcionar se ela mudar. Confira se os termos da corretora permitem esse uso na sua conta.
