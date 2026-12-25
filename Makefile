.PHONY: check example

check:
	python3 -B -m unittest discover -s tests -v
	python3 -B slopwiki.py example --search full --check

example:
	python3 -B slopwiki.py example --search full -o build/example
