.PHONY: build test demo grafico serve assets check clean

build:
	python3 -m compileall -q src bin/ara678

test:
	python3 -m unittest discover -s tests -v

demo:
	./bin/ara678 demo

grafico:
	./bin/ara678 grafico assets/grafico.svg

serve:
	./bin/ara678 serve

assets:
	python3 tools/make_assets.py

check: test
	./bin/ara678 demo > /dev/null
	./bin/ara678 painel exemplo/execucoes.json > /dev/null
	./bin/ara678 grafico /tmp/grafico-678.svg
	diff assets/grafico.svg /tmp/grafico-678.svg

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
