# Publicar no GitHub e no Streamlit Community Cloud

Faça tudo na sua máquina (`C:\projetos\fuel-intelligence`). Nada aqui precisa de senha do banco.

## 1. Antes de subir: checklist de segurança
Rode no PowerShell e confira cada resposta:

```powershell
git status --short                       # .env NÃO pode aparecer
git check-ignore -v .env                 # deve mostrar a regra do .gitignore
Select-String -Path .env.example -Pattern PGPASSWORD   # deve ser só "troque_aqui"
Get-ChildItem app\data | Measure-Object Length -Sum      # tamanho total dos Parquets (precisa ficar bem abaixo de 1 GB; ideal < 100 MB)
Get-ChildItem -Recurse powerbi,app\data | Sort Length -Desc | Select -First 5 Name,Length   # nenhum arquivo > 100 MB
```

Se algum arquivo passar de 100 MB, **pare** e me avise: o GitHub recusa arquivos grandes.

## 2. Criar o repositório
1. No GitHub, crie um repositório **vazio** (sem README, sem .gitignore, sem licença): `fuel-intelligence`.
2. No terminal:

```powershell
cd C:\projetos\fuel-intelligence
git init -b main
git add .
git status                               # leia a lista inteira antes de seguir
git commit -m "Fuel Intelligence: pipeline, painel Streamlit e relatório Power BI"
git remote add origin https://github.com/SEU_USUARIO/fuel-intelligence.git
git push -u origin main
```

Se o `git status` mostrar `data/raw`, `data/interim`, `data/processed` ou `.env`, não faça o commit.

## 3. Painel online (Streamlit Community Cloud)
1. Entre em https://share.streamlit.io com sua conta do GitHub.
2. **New app** → repositório `fuel-intelligence`, branch `main`, arquivo principal `app/main.py`.
3. Em **Advanced settings**, escolha Python 3.12.
4. Faça o deploy. O app usa só `app/data/*.parquet`, então não precisa de banco nem de segredos.
5. Se a instalação falhar por causa do `requirements.txt` (ele tem pacotes de coleta que o painel não usa), me mande o log: eu separo um `requirements` leve para o painel.

Depois copie a URL do painel para o README (linha "Painel Streamlit").

## 4. Power BI
O arquivo `powerbi/fuel_intelligence.pbix` sobe junto. Ele lê Parquets pela pasta de `app/data` do seu PC (parâmetro `PastaDados`), então quem baixar o repositório precisa ajustar esse parâmetro. Está explicado no `docs/powerbi/GUIA_POWERBI.md`. Para o portfólio, publique também 2 ou 3 prints das páginas em `reports/figures/`.

## 5. Licença
Não adicionei licença, porque é decisão sua. Sem licença, o código fica visível, mas ninguém tem direito de reutilizar. Para portfólio, a MIT é comum.
