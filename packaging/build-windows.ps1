$builder = Join-Path $PSScriptRoot 'build_portable.py'
python $builder @args
exit $LASTEXITCODE
