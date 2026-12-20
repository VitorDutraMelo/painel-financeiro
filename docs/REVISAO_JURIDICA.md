# Material para revisão jurídica

Textos em análise, escritos sem participação de advogado:

- [Termos de Uso](../frontend/src/legal/termos.md)
- [Política de Privacidade](../frontend/src/legal/privacidade.md)
- [Aviso de risco antes do vínculo](../frontend/src/legal/risco.md)

## O que o sistema faz
- Lê saldo e histórico das contas reais do próprio usuário. Na IQ Option, por um programa no computador dele. Na IQ Option e na Bullex, também pelo servidor, com autorização dada na página da corretora (pronto, aguardando credenciais). Não opera nem movimenta dinheiro.
- Guarda no Cloudflare: nome, e-mail, resumo da senha, operações, saldo, configurações e, na conexão pelo site, o código de acesso cifrado. A senha da corretora não passa pelo servidor.
- É gratuito, mantido por uma pessoa física, com cadastro aberto desde 20/12/2026. O código tem licença MIT.

## Como o aceite é registrado
- No cadastro, duas caixas desmarcadas: maioridade e documentos. O servidor recusa o cadastro sem elas.
- Contas antigas e versões novas: o painel fica bloqueado até o aceite, com saída para exportar, sair ou excluir a conta.
- Antes de vincular a corretora, aviso próprio com aceite separado.
- São guardados documento, versão, data e hora. Não são guardados IP nem cópia do texto; cada versão fica no histórico do repositório. Ao excluir a conta, o registro também é apagado.

## Perguntas para o advogado
1. **Corretora:** qual o risco de usar e distribuir um conector sem autorização da IQ Option? E de o servidor acessar contas com autorização do titular, se os termos das duas corretoras proíbem acesso de terceiros? O mantenedor pode responder por bloqueios de contas de usuários?
2. **CVM:** divulgar uma ferramenta ligada à IQ Option e à Bullex no Brasil pode ser visto como promoção de oferta irregular? Considere o [Ato Declaratório 17.790/2020](https://www.gov.br/cvm/pt-br/assuntos/noticias/2020/alerta-de-atuacao-irregular-no-mercado-forex-f4860d85450b493c9cd6c8fa7ae22005/) e a [decisão de 24/03/2026](https://conteudo.cvm.gov.br/decisoes/2026/20260324_R1/20260324_D2718.html), em processo ainda sem julgamento, e o [Ato Declaratório 23.539/2025](https://www.gov.br/cvm/pt-br/assuntos/noticias/2025/cvm-alerta-para-atuacao-irregular-da-digital-smart-llc-bullex-e-seu-responsavel), sobre a Bullex.
3. **Atividade:** painel, metas e alertas de risco podem ser confundidos com consultoria ou análise de valores mobiliários?
4. **Marca:** o uso do nome da corretora, só para identificar a integração, está adequado?
5. **Consumidor:** sendo gratuito, o CDC se aplica? A limitação de responsabilidade é válida?
6. **LGPD, bases legais:** contrato, legítimo interesse e exercício de direitos estão corretos? Dados financeiros pedem consentimento em destaque?
7. **LGPD, encarregado:** o mantenedor se enquadra como agente de pequeno porte na Resolução CD/ANPD nº 2/2022, com dispensa do encarregado e canal de contato? Qual contato deve constar?
8. **LGPD, transferência internacional:** qual mecanismo do art. 33 cobre a hospedagem na Cloudflare?
9. **Maioridade:** a declaração basta ou é preciso verificar a idade?
10. **Prova do aceite:** convém manter o registro depois da exclusão da conta? Por quanto tempo?
11. **Marco Civil:** há dever de guardar registros de acesso (art. 15) neste caso, sendo pessoa física?
12. **Identificação:** quais dados do responsável precisam aparecer nas páginas públicas?

## Antes de valer
- [ ] Textos revisados
- [ ] E-mail de contato incluído nos dois documentos (hoje: página de pedidos do repositório)
- [ ] Frase "Texto ainda não revisado por advogado" retirada de `frontend/src/pages/Legal.tsx`
- [ ] Nova versão publicada, com novo aceite de todos
