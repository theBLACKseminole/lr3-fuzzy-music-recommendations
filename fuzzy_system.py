"""ЛР №3. Нечёткая система формирования музыкальных рекомендаций."""
from pathlib import Path
import sys
from math import isfinite, prod
from html import escape
import webbrowser

RULES_FILE = Path(__file__).with_name("fuzzy_rules.txt")


class FuzzySet:
    def __init__(self, name, params):
        self.name, self.a, self.b, self.c = name, *map(float, params)

    def membership(self, x):
        if x < self.a or x > self.c:
            return 0.0
        if self.a == self.b and x <= self.b:
            return 1.0
        if self.b == self.c and x >= self.b:
            return 1.0
        if x <= self.b:
            return (x - self.a) / (self.b - self.a)
        return (self.c - x) / (self.c - self.b)


class Variable:
    def __init__(self, name, low, high):
        self.name, self.low, self.high, self.terms = name, float(low), float(high), {}

    def fuzzify(self, value):
        return {name: term.membership(value) for name, term in self.terms.items()}


class Rule:
    def __init__(self, conditions, conclusion):
        self.conditions, self.conclusion = conditions, conclusion

    def weight(self, fuzzified, op="min"):
        values = [fuzzified.get(name, {}).get(term, 0.0) for name, term in self.conditions]
        return min(values) if op == "min" else prod(values)


class FuzzySystem:
    def __init__(self):
        self.variables, self.rules = {}, []

    def load(self, filename):
        current = None
        for raw in Path(filename).read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if parts[0] == "VAR":
                current = Variable(parts[1], parts[2], parts[3])
                self.variables[current.name] = current
            elif parts[0] == "TERM":
                current.terms[parts[1]] = FuzzySet(parts[1], parts[3:])
            elif parts[0] == "ЕСЛИ":
                left, right = line[5:].split(" ТО ")
                conditions = [tuple(item.split("=")) for item in left.split(" И ")]
                self.rules.append(Rule(conditions, tuple(right.split("="))))

    def infer(self, inputs, implication="min", aggregation="max", mechanism="mamdani", return_curve=False):
        if not self.rules:
            raise ValueError("База правил пуста")
        for name, value in inputs.items():
            if name not in self.variables:
                raise ValueError(f"Неизвестная переменная: {name}")
            variable = self.variables[name]
            if not isfinite(value) or not variable.low <= value <= variable.high:
                raise ValueError(f"{name}: введите число от {variable.low:g} до {variable.high:g}")
        fuzzy = {name: self.variables[name].fuzzify(value) for name, value in inputs.items()}
        out_name = self.rules[0].conclusion[0]
        output = self.variables[out_name]
        weights = [rule.weight(fuzzy) for rule in self.rules]
        if mechanism == "larsen":
            numerator = sum(w * output.terms[rule.conclusion[1]].b for rule, w in zip(self.rules, weights))
            return numerator / sum(weights) if sum(weights) else 0.0
        xs = [output.low + (output.high - output.low) * i / 500 for i in range(501)]
        aggregated = [0.0] * len(xs)
        for rule, weight in zip(self.rules, weights):
            if not weight:
                continue
            curve = [output.terms[rule.conclusion[1]].membership(x) for x in xs]
            curve = [min(y, weight) if implication == "min" else y * weight for y in curve]
            aggregated = [max(a, y) if aggregation == "max" else a + y for a, y in zip(aggregated, curve)]
        total = sum(aggregated)
        result = sum(x * y for x, y in zip(xs, aggregated)) / total if total else 0.0
        return (result, xs, aggregated) if return_curve else result


def run_all(system, inputs, show_plot=True):
    values = [
        ("Мамдани MIN + MAX", system.infer(inputs, "min", "max")),
        ("Мамдани PRODUCT + MAX", system.infer(inputs, "prod", "max")),
        ("Мамдани MIN + SUM", system.infer(inputs, "min", "sum")),
        ("Ларсен", system.infer(inputs, mechanism="larsen")),
    ]
    print("Входные данные:", inputs)
    print("Интенсивность рекомендации (0..100):")
    for name, value in values:
        print(f"  {name}: {value:.2f}")
    if show_plot:
        path = save_plot(system, inputs, values)
        print(f"\nГрафик «Приоритет диагностики, баллы»: {path}")
        if "--no-open" not in sys.argv:
            try:
                if not webbrowser.open(path.as_uri()):
                    print("Откройте файл графика двойным щелчком.")
            except webbrowser.Error:
                print("Откройте файл графика двойным щелчком.")
    return values


def save_plot(system, inputs, values):
    """Сохранить графики нечёткого вывода в HTML без внешних библиотек."""
    panels = []
    variants = [("min", "max"), ("prod", "max"), ("min", "sum")]
    for index, (implication, aggregation) in enumerate(variants):
        score, xs, ys = system.infer(inputs, implication, aggregation, return_curve=True)
        # SUM может превысить 1: шкала показывает фактическую сумму вкладов правил.
        ymax = max(1.0, max(ys)) * 1.12
        points = " ".join(f"{65 + x * 5.1:.2f},{280 - y / ymax * 220:.2f}" for x, y in zip(xs, ys))
        elements = []
        for tick in range(0, 101, 20):
            px = 65 + tick * 5.1
            elements.append(f'<line x1="{px}" y1="60" x2="{px}" y2="280" class="grid"/><text x="{px}" y="301" text-anchor="middle">{tick}</text>')
        for tick in range(5):
            py = 280 - tick * 55
            elements.append(f'<line x1="65" y1="{py}" x2="575" y2="{py}" class="grid"/><text x="55" y="{py + 5}" text-anchor="end">{tick * ymax / 4:.2f}</text>')
        px = 65 + score * 5.1
        elements.extend([
            f'<polygon points="65,280 {points} 575,280" fill="#dbeafe"/>',
            f'<polyline points="{points}" fill="none" stroke="#2563eb" stroke-width="2.5"/>',
            f'<line x1="{px}" y1="60" x2="{px}" y2="280" stroke="#dc2626" stroke-width="2" stroke-dasharray="7 5"/>',
            f'<text x="320" y="32" text-anchor="middle" class="title">{escape(values[index][0])} — {score:.2f} балла</text>',
            '<text x="320" y="335" text-anchor="middle">Приоритет диагностики, баллы</text>',
            '<text x="18" y="170" transform="rotate(-90 18 170)" text-anchor="middle">Суммарная принадлежность</text>',
        ])
        panels.append('<svg viewBox="0 0 620 360" role="img" aria-label="График нечёткого вывода">' + ''.join(elements) + '</svg>')
    bars = []
    for index, (name, score) in enumerate(values):
        y = 70 + index * 65
        bars.append(f'<text x="25" y="{y}">{escape(name)}</text><rect x="25" y="{y + 10}" width="{score * 4.7:.2f}" height="19" rx="3" fill="#2563eb"/><text x="{35 + score * 4.7:.2f}" y="{y + 26}">{score:.2f}</text>')
    panels.append('<svg viewBox="0 0 620 360" role="img" aria-label="Сравнение результатов"><text x="310" y="32" text-anchor="middle" class="title">Сравнение методов — баллы от 0 до 100</text>' + ''.join(bars) + '</svg>')
    summary = ', '.join(f'{escape(name)}: {value:g}' for name, value in inputs.items())
    page = ('<!doctype html><html lang="ru"><meta charset="utf-8"><title>Приоритет диагностики, баллы</title>'
            '<style>body{font-family:Arial,sans-serif;margin:28px;color:#172033;background:#f6f8fc}h1{font-size:26px}p{line-height:1.5}.panels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;max-width:1400px}svg{width:100%;background:white;border:1px solid #dbe1eb;border-radius:10px}svg text{font-size:13px;fill:#172033}svg .title{font-weight:bold;font-size:16px}.grid{stroke:#e2e8f0;stroke-width:1}@media(max-width:800px){.panels{grid-template-columns:1fr}}</style>'
            '<h1>Приоритет диагностики, баллы</h1><p>Музыкальные рекомендации · ' + summary + '</p>'
            '<p>По горизонтали — выходная оценка от 0 до 100 баллов. Голубая область — результат объединения правил; красная линия — центр тяжести. Для SUM показана сумма вкладов, которая может быть больше единицы.</p>'
            '<div class="panels">' + ''.join(panels) + '</div></html>')
    path = Path(__file__).with_name("priority_plot.html")
    path.write_text(page, encoding="utf-8")
    return path.resolve()


def demo():
    system = FuzzySystem(); system.load(RULES_FILE)
    print(f"Загружено правил: {len(system.rules)}")
    run_all(system, {"Энергия": 82, "Новизна": 68, "Время": 55})


def main():
    system = FuzzySystem(); system.load(RULES_FILE)
    if "--demo" in sys.argv:
        demo(); return
    print("Нечёткая система музыкальных рекомендаций")
    energy = read_number("Энергия пользователя (0..100): ")
    novelty = read_number("Открытость к новизне (0..100): ")
    duration = read_number("Доступное время (0..100): ")
    run_all(system, {"Энергия": energy, "Новизна": novelty, "Время": duration})


def read_number(prompt):
    while True:
        try:
            value = float(input(prompt).strip().replace(",", "."))
            if isfinite(value) and 0 <= value <= 100:
                return value
        except ValueError:
            pass
        print("Введите число от 0 до 100 (например, 55 или 55,5).")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nВвод завершён. Для диалога запустите программу в терминале; для примера используйте --demo.")
    except (OSError, ValueError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        sys.exit(1)
