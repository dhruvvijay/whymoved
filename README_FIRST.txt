WHYMOVED - READ THIS FIRST
==========================

You need: Windows, Python 3.12 or 3.13 (python.org, tick "Add Python to PATH"), and for the
deploy a free GitHub account and a free Render account.


A) RUN IT ON YOUR COMPUTER (about 3 minutes)
--------------------------------------------
1. Right-click the zip > Extract All > pick a NEW empty folder (for example D:\WhyMoved).
   After extracting, you must see the folders  src, web, tests, docs  directly inside that
   folder. If they are inside one more folder, move them up one level.
2. Open that folder in VS Code (File > Open Folder), open a terminal (Terminal > New Terminal).
3. Run:
       powershell -ExecutionPolicy Bypass -File .\START_HERE.ps1
   The first run creates a virtual environment and installs what is needed.
4. Open  http://127.0.0.1:8001/  in your browser.
   - To see the "Try it as a guest" button, start with:
         powershell -ExecutionPolicy Bypass -File .\START_HERE.ps1 -Guest
     Otherwise click "Create an account" and use the app normally.
   - "Try sample data" gives you a file with a planted answer, so you can see a result at once.
   - Upload an annual-report workbook (Screener.in style) to see ratios, ROE split and watchlist.
5. Stop it with Ctrl+C.

Check that everything works (new terminal, same folder, after step 3):
       .\.venv\Scripts\Activate.ps1
       pip install pytest ruff
       python -m pytest -q
       python scripts/smoke_test.py http://127.0.0.1:8001


B) PUT IT ON GITHUB
-------------------
In the project folder (an empty GitHub repository called whymoved must already exist):
       git init
       git branch -M main
       git add .
       git commit -m "WhyMoved"
       git remote add origin https://github.com/YOUR-USERNAME/whymoved.git
       git push -u origin main
If the repository already has older commits and you want to replace them, use
"git push -u origin main --force" (this overwrites the old history).
Then open the repository's Actions tab: the checks should go green.


C) DEPLOY A LIVE DEMO ON RENDER (free)
--------------------------------------
1. Render dashboard > New > Blueprint > connect GitHub > choose the whymoved repository > Apply.
   Render reads render.yaml (Python 3.13, guest mode on, 10 MB uploads).
2. Wait for the first deploy, then open the address Render shows (something.onrender.com).
   Add /health to it: you should see {"status":"ok"}.
3. On the sign-in page click "Try it as a guest".
4. Check it:  python scripts/smoke_test.py https://YOUR-SERVICE.onrender.com

The free plan sleeps after 15 minutes (first visit takes about a minute) and forgets all
accounts and files at every restart. That is fine for a demo link on a resume; say
"may take a minute to wake" next to it. Full notes: docs/DEPLOY.md.


WHERE THINGS ARE
----------------
README.md            what it is, status, benchmark, limits
docs/PORTFOLIO.md    resume bullets, 2-minute demo script, interview answers
docs/DEPLOY.md       hosting notes
docs/img/demo.mp4    30-second demo video (also demo.gif)
src/whymoved/        the code        web/  the browser app        tests/  the tests
