# invoicer

A deliberately small billing package used by Witness's demo and tests. It has three
conventions that matter to the team, each with a check:

- money is `Decimal`, never `float`
- every public function and class has a docstring
- tax is charged on the subtotal and rounded half up to two places

Run the checks with `python3 -m unittest discover -s tests -q`.
