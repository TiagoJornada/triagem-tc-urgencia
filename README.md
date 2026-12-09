# Triagem de TC de urgência

Aplicação web da UDI/HC-UFPE para classificar pedidos de tomografia em regime de urgência pela indicação clínica, segundo o protocolo institucional de priorização P0–P4.

Para cada pedido, a aplicação informa:

- o nível de prioridade, o tempo-alvo e a conduta para o laudo;
- se **o exame pode ficar para o dia seguinte** e se **o laudo pode esperar**;
- os critérios encontrados no texto, com o trecho que os acionou e a diretriz que sustenta cada um;
- o exame ou procedimento que vem antes da TC ou pode dispensá-la (D-dímero, US, radiografia, ECG e troponina etc.);
- alertas sobre o pedido (protocolo inadequado, exame incoerente com a suspeita, gestante, paciente pediátrico, contraste) e o que falta na requisição.

O radiologista registra se concorda com a classificação ou reclassifica o pedido. Todas as classificações e avaliações ficam gravadas numa planilha Google, para revisão periódica dos critérios.

> Ferramenta de apoio à triagem, baseada em busca de termos no texto do pedido. Não substitui a avaliação clínica nem a decisão do radiologista.

## Estrutura

```
app.py                   interface (Streamlit)
triagem/motor.py         lógica de classificação
triagem/criterios.json   níveis, regras, alternativas e referências
triagem/armazenamento.py gravação e leitura na planilha (via Apps Script)
apps_script/Code.gs      script da planilha que recebe os registros
tests/test_motor.py      casos de referência
render.yaml              configuração de implantação no Render
```

## 1. Planilha de registros (Google Sheets)

1. Crie uma planilha nova no Google Drive institucional, por exemplo "Triagem TC – Registros".
2. Em **Extensões › Apps Script**, apague o conteúdo e cole o arquivo `apps_script/Code.gs`. Salve.
3. Em **Configurações do projeto › Propriedades do script**, adicione a propriedade `TOKEN` com um valor longo e aleatório (por exemplo, 32 letras e números). Guarde esse valor.
4. Clique em **Implantar › Nova implantação**, tipo **App da Web**:
   - Executar como: **Eu**;
   - Quem pode acessar: **Qualquer pessoa**.
5. Autorize o acesso e copie a **URL do App da Web** (termina em `/exec`).

A aba `Registros` é criada automaticamente no primeiro envio. O token impede que alguém sem ele grave ou leia a planilha, mesmo conhecendo a URL.

## 2. Implantação no Render

1. No Render, **New › Blueprint** e escolha este repositório (o `render.yaml` já define o serviço).
2. Preencha as variáveis de ambiente:
   - `SHEETS_WEBHOOK_URL`: a URL do App da Web (passo 1.5);
   - `SHEETS_TOKEN`: o mesmo valor da propriedade `TOKEN`.
3. Conclua. O endereço fica no formato `https://triagem-tc-urgencia.onrender.com`.

No plano gratuito, o serviço "dorme" após um período sem uso e o primeiro acesso demora cerca de um minuto, como no Livro Digital de Registros.

Sem as variáveis de ambiente, a aplicação funciona, mas não grava nada e avisa na tela.

## 3. Acesso pelo Microsoft Teams

No canal da residência: **+ (Adicionar uma guia) › Site**, cole o endereço do Render e dê o nome "Triagem TC". A aplicação abre dentro do Teams. Também é possível só fixar o link numa mensagem do canal.

## Proteção de dados

A indicação clínica é dado de saúde, mesmo sem identificação. A aplicação avisa para não informar nome, prontuário ou outros identificadores, mas a planilha e a hospedagem são serviços externos ao hospital. Antes de abrir para uso amplo, valide o fluxo com a TI e com o encarregado de dados (LGPD) da Ebserh. A planilha deve ficar numa conta institucional, com compartilhamento restrito à coordenação.

## Atualizar os critérios

As regras estão em `triagem/criterios.json`. Cada regra tem nível base, condição de elevação, expressão de busca, exame ou método recomendado e fonte. Ao alterar uma regra:

1. ajuste `VERSAO_REGRAS` em `triagem/motor.py` (a versão vai para cada registro da planilha);
2. rode os testes: `python -m pytest -q`;
3. faça o commit; o Render reimplanta sozinho.

As discordâncias registradas pelos radiologistas, na aba **Registros** da aplicação ou na planilha, indicam onde as regras erram.

## Execução local

```bash
pip install -r requirements.txt
export SHEETS_WEBHOOK_URL="https://script.google.com/macros/s/.../exec"   # opcional
export SHEETS_TOKEN="..."                                                  # opcional
streamlit run app.py
```

## Referências

As referências completas de cada critério estão na aba **Critérios e referências** da aplicação e em `triagem/criterios.json`.
