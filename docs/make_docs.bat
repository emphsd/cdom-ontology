@echo off
REM cdom documentation with Widoco (https://github.com/dgarijo/Widoco/releases).
REM Put the Widoco jar (widoco-...-jar-with-dependencies*.jar) in this folder, or set WIDOCO_JAR.
REM Output: docs\site\index-en.html (and index-fr.html).

cd /d "%~dp0"

if "%WIDOCO_JAR%"=="" for %%f in (widoco-*-jar-with-dependencies*.jar) do set WIDOCO_JAR=%%f
if "%WIDOCO_JAR%"=="" (
  echo Widoco jar not found: download it from https://github.com/dgarijo/Widoco/releases into %~dp0
  exit /b 1
)

REM 1. one Turtle file from the modules (add --no-imports if Widoco cannot reach BOT, SOSA, QUDT...)
python build_doc.py %* || exit /b 1

REM 2. the documentation
java -jar "%WIDOCO_JAR%" -ontFile cdom-doc.ttl -outFolder site ^
  -getOntologyMetadata -lang en-fr -uniteSections -webVowl ^
  -includeAnnotationProperties -noPlaceHolderText -rewriteAll || exit /b 1

echo.
echo Done: open site\index-en.html
