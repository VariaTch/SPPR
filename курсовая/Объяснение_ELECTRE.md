# ELECTRE III: от слов постановки к формулам и к `electre.py`

Опора: `Постановка_ELECTRE_йога.md` (раздел 2 и проверочный пример),  
код `electre.py`.

Модуль не ходит в базу и не рисует страницы.  
На вход — матрица «формат × критерий», направления, веса и пороги.  
На выход — матрица достоверности и частичный предпорядок.

---

# Часть I. Слова постановки → формулы

## 1. Что сравниваем

Есть альтернативы \(a, b\) (форматы йоги) и критерии \(k = 1,\ldots,m\) (в сервисе \(m = 8\)).

| Обозначение | Смысл | В коде |
|---|---|---|
| \(g_k(a)\) | оценка альтернативы \(a\) по критерию \(k\) | `values[i][k]` |
| \(w_k > 0\), \(\sum w_k = 1\) | вес критерия | `weights[k]` |
| \(q_k \le p_k \le v_k\) | пороги безразличия, предпочтения, вето | `Threshold(q, p, v)` |
| критерий-выгода | чем больше \(g_k\), тем лучше | `benefit[k] = True` |
| критерий-затраты | чем меньше \(g_k\), тем лучше | `benefit[k] = False` |

Утверждение, которое проверяет метод: **«\(a\) не хуже \(b\)»**.

## 2. Отставание

Сначала все критерии приводят к одной шкале «насколько \(a\) хуже \(b\)».  
Положительное число — \(a\) отстаёт.

Для критерия-выгоды:

\[
\delta_k(a,b) = g_k(b) - g_k(a).
\]

Для критерия-затраты (меньшее лучше, поэтому разность наоборот):

\[
\delta_k(a,b) = g_k(a) - g_k(b).
\]

Это функция `_lag`.

## 3. Согласие по одному критерию

Индекс согласия \(c_k(a,b)\in[0,1]\) — насколько критерий \(k\) поддерживает «\(a\) не хуже \(b\)».

\[
c_k(a,b)=
\begin{cases}
1, & \delta_k(a,b)\le q_k,\\[6pt]
\dfrac{p_k-\delta_k(a,b)}{p_k-q_k}, & q_k<\delta_k(a,b)<p_k,\\[10pt]
0, & \delta_k(a,b)\ge p_k.
\end{cases}
\]

Словами:

- отставание не больше \(q\) — критерий полностью согласен (\(c=1\)), в том числе если \(a\) лучше \(b\) (\(\delta<0\));
- отставание хотя бы \(p\) — критерий не согласен (\(c=0\));
- между \(q\) и \(p\) согласие убывает линейно.

Это `_concordance`.

## 4. Несогласие и вето по одному критерию

Индекс несогласия \(d_k(a,b)\in[0,1]\):

\[
d_k(a,b)=
\begin{cases}
0, & \delta_k(a,b)\le p_k,\\[6pt]
\dfrac{\delta_k(a,b)-p_k}{v_k-p_k}, & p_k<\delta_k(a,b)<v_k,\\[10pt]
1, & \delta_k(a,b)\ge v_k.
\end{cases}
\]

Словами:

- пока отставание не больше \(p\), несогласия нет;
- между \(p\) и \(v\) несогласие растёт линейно;
- отставание достигло \(v\) — **вето**: \(d_k=1\).

Это `_discordance`.

## 5. Сводное согласие

\[
C(a,b)=\sum_{k=1}^{m} w_k\, c_k(a,b).
\]

В коде: `agreement = sum(parts)`, где `parts` — уже произведения \(w_k c_k\).

## 6. Достоверность пары

\[
\sigma(a,b)=
\begin{cases}
0, & \text{если хотя бы одно } d_k(a,b)=1,\\[8pt]
C(a,b)\displaystyle\prod_{\substack{k:\\ d_k(a,b)>C(a,b)}}
\dfrac{1-d_k(a,b)}{1-C(a,b)}
& \text{иначе.}
\end{cases}
\]

Словами из постановки:

- вето обнуляет утверждение «\(a\) не хуже \(b\)», остальные критерии его не спасают;
- если вето нет, но по какому-то критерию несогласие больше сводного согласия, достоверность умножается на \((1-d_k)/(1-C)\) по каждому такому критерию;
- множитель берётся от исходного \(C\), а не от уже уменьшенной достоверности.

Это `_credibility`. Имена критериев с \(d_k=1\) попадают в `vetoes[i][j]`.

Диагональ матрицы не считается: сравнивать формат с самим собой не нужно, там остаётся 0.

## 7. Срез дистилляции

Порог различения:

\[
s(\lambda)=0{,}3-0{,}15\lambda.
\]

Для текущего множества альтернатив \(A\):

\[
\lambda_0=\max_{\substack{a,b\in A\\ a\neq b}}\sigma(a,b),
\qquad
\lambda_1=\max\{\sigma(a,b): \sigma(a,b)<\lambda_0-s(\lambda_0)\}
\]

(если таких \(\sigma\) нет, \(\lambda_1=0\)).

На этом срезе \(a\) **превосходит** \(b\), если

\[
\sigma(a,b)>\lambda_1
\quad\text{и}\quad
\sigma(a,b)>\sigma(b,a)+s\bigl(\sigma(a,b)\bigr).
\]

Это `_cut`. Функция `s_threshold` — формула \(s(\lambda)\).

## 8. Квалификация и два прохода

Квалификация альтернативы на срезе:

\[
Q(a)=\bigl|\{b: a\text{ превосходит }b\}\bigr|
-
\bigl|\{b: b\text{ превосходит }a\}\bigr|.
\]

- **Нисходящая** дистилляция каждый раз забирает альтернативы с **наибольшей** \(Q\) и ставит их на следующее место сверху.
- **Восходящая** забирает альтернативы с **наименьшей** \(Q\) и ставит их снизу. В коде список потом переворачивают, чтобы индекс 0 снова был лучшим местом.

Если в выбранную группу попало несколько форматов и внутри группы кто-то кого-то превосходит, группу разбирают тем же правилом, наружу выходит только крайний класс.

Это `_extreme_class` и `_distill`.

## 9. Пересечение двух дистилляций

Пусть \(r^\downarrow(a)\) и \(r^\uparrow(a)\) — места \(a\) в нисходящей и восходящей дистилляциях (1 — лучшее).

| Отношение | Условие | `kind` в коде |
|---|---|---|
| \(a\) строго предпочтительнее \(b\) | \(r^\downarrow(a)\le r^\downarrow(b)\), \(r^\uparrow(a)\le r^\uparrow(b)\), и хотя бы одно неравенство строгое | `a_preferred` |
| безразличие | места совпали в обеих | `indifference` |
| несравнимость | одна дистилляция ставит \(a\) выше, другая — ниже | `incomparable` |

Если разбиения на места совпали, `agreed = True`, и `classes` — это общий предпорядок.  
Иначе `classes` нет: сервис не назначает паре искусственный номер.

Это `_places`, `_relation`, `_same_partition`.

---

# Часть II. Какая функция считает какую формулу

| Формула | Функция | Строки |
|---|---|---|
| проверка входа: веса, \(0\le q\le p\le v\), нет пустых оценок | `_validate` | 97–116 |
| \(\delta_k(a,b)\) | `_lag` | 119–123 |
| \(c_k(a,b)\) | `_concordance` | 126–134 |
| \(d_k(a,b)\) | `_discordance` | 137–145 |
| \(C(a,b)\) и \(\sigma(a,b)\) | `_credibility` | 148–166 |
| \(s(\lambda)\) | `s_threshold` | 53–54 |
| \(\lambda_0,\lambda_1\) и «\(a\) превосходит \(b\)» | `_cut` | 200–215 |
| \(Q(a)\) и крайний класс | `_extreme_class` | 182–197 |
| нисходящая / восходящая дистилляция | `_distill` | 169–178 |
| места и вид пары | `_places`, `_relation` | 218–237 |
| сборка всего прогона | `solve` | 57–94 |

Порядок внутри `solve`:

1. проверить вход;
2. для каждой упорядоченной пары \((i,j)\), \(i\neq j\), посчитать \(\sigma\) и список вето;
3. прогнать две дистилляции;
4. для каждой неупорядоченной пары записать предпочтение / безразличие / несравнимость.

---

# Часть III. Построчный разбор `electre.py`

Формат как в `Построчный_разбор_ключевых_задач.md`: фрагмент → зачем каждая важная строка.

## 1. Структуры данных (строки 12–50)

```python
class ElectreError(ValueError):
    ...

@dataclass(frozen=True)
class Threshold:
    q: float
    p: float
    v: float

@dataclass(frozen=True)
class Alternative:
    key: str
    values: tuple[float, ...]

@dataclass(frozen=True)
class PairRelation:
    a: str
    b: str
    kind: str
```

| Строка | Зачем |
|---|---|
| `ElectreError(ValueError)` | Своя ошибка входа. Её ловит веб и показывает текст, не падая «сырым» исключением |
| `Threshold` | Одна тройка \((q,p,v)\) на критерий. `frozen` — порог после создания не меняют |
| `Alternative.key` | Имя или id формата. По нему потом собирают места |
| `Alternative.values` | Строка матрицы: \(g_1,\ldots,g_m\) в фиксированном порядке критериев |
| `PairRelation.kind` | Итог пересечения дистилляций: `a_preferred`, `b_preferred`, `indifference`, `incomparable` |

```python
@dataclass
class ElectreResult:
    keys: list[str]
    credibility: list[list[float]]
    vetoes: list[list[tuple[str, ...]]]
    descending: list[list[str]]
    ascending: list[list[str]]
    ...
    def classes(self):
        if self.agreed:
            return self.descending
        return None
```

| Поле | Формула / смысл |
|---|---|
| `keys` | порядок строк и столбцов матрицы \(\sigma\) |
| `credibility[i][j]` | \(\sigma(a_i, a_j)\), «\(a_i\) не хуже \(a_j\)» |
| `vetoes[i][j]` | имена критериев, где \(d_k(a_i,a_j)=1\) |
| `descending` | места сверху вниз: список классов, внутри класса — ключи |
| `ascending` | то же для восходящей, уже перевёрнуто «лучшие сверху» |
| `classes` | общий предпорядок, только если оба прохода дали одно и то же разбиение |

## 2. Порог различения (строки 53–54)

```python
def s_threshold(lam: float) -> float:
    return 0.3 - 0.15 * lam
```

Это \(s(\lambda)=0{,}3-0{,}15\lambda\) из постановки.  
Чем выше срез \(\lambda\), тем уже «зона неразличимости» двух достоверностей.

## 3. `solve` — сборка (строки 57–94)

```python
if not alternatives:
    return ElectreResult([], [], [], [], [], [], True)
_validate(...)
values = [alt.values for alt in alternatives]
keys = [alt.key for alt in alternatives]
n = len(alternatives)
credibility = [[0.0] * n for _ in range(n)]
vetoes = [[() for _ in range(n)] for _ in range(n)]
```

| Строка | Зачем |
|---|---|
| пустой список | после жёсткого отбора матрица может быть пустой; модуль возвращает пустой результат, а не ошибку |
| `_validate` | до формул: веса, пороги, полнота строк |
| `values`, `keys` | числа отдельно от имён, чтобы формулы не таскали объекты |
| матрицы нулей | диагональ так и останется 0: пару \((i,i)\) цикл пропускает |

```python
for i in range(n):
    for j in range(n):
        if i == j:
            continue
        cred, veto = _credibility(...)
        credibility[i][j] = cred
        vetoes[i][j] = tuple(veto)
```

Двойной цикл — все упорядоченные пары.  
\(\sigma(a,b)\) и \(\sigma(b,a)\) считаются отдельно: «\(a\) не хуже \(b\)» и «\(b\) не хуже \(a\)» — разные утверждения.

```python
descending = _distill(credibility, n, "down")
ascending = _distill(credibility, n, "up")
desc_keys = [[keys[i] for i in group] for group in descending]
...
for i in range(n):
    for j in range(i + 1, n):
        relations.append(_relation(...))
agreed = _same_partition(desc_keys, asc_keys)
```

| Строка | Зачем |
|---|---|
| два вызова `_distill` | нисходящая и восходящая дистилляции |
| `keys[i]` | внутри дистилляции индексы `0…n-1`, наружу — имена форматов |
| цикл `j` от `i+1` | отношение пары пишется один раз, не дважды |
| `_same_partition` | можно ли показать один список мест |

## 4. Проверка входа (строки 97–116)

```python
if not (len(benefit) == len(weights) == len(thresholds) == m):
    raise ElectreError(...)
if any(w <= 0 for w in weights):
    raise ElectreError("Веса должны быть положительными")
if abs(sum(weights) - 1) > 1e-6:
    raise ElectreError("Сумма весов должна быть равна 1")
for threshold in thresholds:
    if not (0 <= threshold.q <= threshold.p <= threshold.v):
        raise ElectreError("Для каждого критерия нужно 0 ≤ q ≤ p ≤ v")
```

Это дословные технические требования постановки.  
Допуск `1e-6` нужен из‑за двоичных дробей: сумма восьми весов \(1/8\) в float не всегда бит-в-бит равна 1.

Дальше по каждой альтернативе:

| Проверка | Зачем |
|---|---|
| ключ уже встречался | иначе два формата склеятся в одном месте дистилляции |
| длина строки \(\neq m\) | нельзя считать \(c_k\) по чужому столбцу |
| `value != value` | это проверка на NaN: «пустое значение в столбце» |

## 5. Отставание `_lag` (строки 119–123)

```python
def _lag(values, i, j, k, benefit):
    if benefit[k]:
        return values[j][k] - values[i][k]
    return values[i][k] - values[j][k]
```

| Ветка | Формула | Пример |
|---|---|---|
| выгода | \(\delta = g_k(b)-g_k(a)\) | поясница 10 у \(b\) и 3 у \(a\) → \(\delta=7\), \(a\) сильно хуже |
| затраты | \(\delta = g_k(a)-g_k(b)\) | перегруз 8 у \(a\) и 1 у \(b\) → \(\delta=7\), меньшее лучше, \(a\) хуже |

Отрицательное \(\delta\) значит «\(a\) лучше \(b\) по этому критерию». Тогда согласие будет 1, несогласие — 0.

## 6. Согласие `_concordance` (строки 126–134)

```python
if lag <= threshold.q:
    return 1.0
if lag >= threshold.p:
    return 0.0
span = threshold.p - threshold.q
if span == 0:
    return 0.0
return (threshold.p - lag) / span
```

| Строка | Кусок формулы |
|---|---|
| `lag <= q` | \(c=1\) |
| `lag >= p` | \(c=0\) |
| `(p - lag) / (p - q)` | линейный участок |
| `span == 0` | защита от деления на 0, если когда-нибудь \(p=q\). При \(p=q\) сюда не попадают: всё уже разобрано двумя первыми `if` |

## 7. Несогласие `_discordance` (строки 137–145)

```python
if lag >= threshold.v:
    return 1.0
if lag <= threshold.p:
    return 0.0
span = threshold.v - threshold.p
if span == 0:
    return 1.0
return (lag - threshold.p) / span
```

| Строка | Кусок формулы |
|---|---|
| `lag >= v` | вето, \(d=1\). Проверяется **первым**, чтобы при \(p=v\) побеждало вето, а не «ещё нет несогласия» |
| `lag <= p` | \(d=0\) |
| `(lag - p) / (v - p)` | линейный рост между \(p\) и \(v\) |
| `span == 0 → 1` | если \(v=p\), любой зазор за порогом — уже вето |

## 8. Достоверность `_credibility` (строки 148–166)

```python
for k, threshold in enumerate(thresholds):
    lag = _lag(values, i, j, k, benefit)
    parts.append(weights[k] * _concordance(lag, threshold))
    disc = _discordance(lag, threshold)
    discordances.append(disc)
    if disc >= 1 - 1e-12:
        veto.append(names[k])
agreement = sum(parts)
if veto:
    return 0.0, veto
cred = agreement
for disc in discordances:
    if disc > agreement + 1e-15:
        cred *= (1 - disc) / (1 - agreement)
return cred, veto
```

| Строка | Формула |
|---|---|
| `weights[k] * _concordance` | слагаемое \(w_k c_k\) |
| `sum(parts)` | \(C(a,b)\) |
| `disc >= 1 - 1e-12` | \(d_k=1\) с допуском на float; имя критерия запоминают для карточки |
| `if veto: return 0.0` | хотя бы одно вето ⇒ \(\sigma=0\), произведение можно не считать |
| `cred = agreement` | старт \(\sigma = C\) |
| `if disc > agreement` | в произведение входят только критерии с \(d_k > C\) |
| `cred *= (1-disc)/(1-agreement)` | один множитель \((1-d_k)/(1-C)\). Делитель — исходное \(C\), не обновлённый `cred` |

Порог `1e-12` / `1e-15` не меняет математику. Он не даёт погрешности float превратить \(d=1\) в \(0{,}999999999999\) или запустить деление, когда \(d\) и \(C\) совпали.

## 9. Дистилляция `_distill` (строки 169–178)

```python
remaining = list(range(n))
groups = []
while remaining:
    chosen = _extreme_class(credibility, remaining, direction)
    groups.append(chosen)
    remaining = [index for index in remaining if index not in set(chosen)]
if direction == "up":
    groups.reverse()
```

| Строка | Зачем |
|---|---|
| `remaining` | кто ещё не получил место |
| `_extreme_class` | крайний класс этого шага: лучшие при `"down"`, худшие при `"up"` |
| `groups.append` | этот класс — следующее место |
| вычитание из `remaining` | выбранные выходят из пула, квалификации пересчитают на меньшем множестве |
| `groups.reverse()` только для `"up"` | восходящая снимала худших первыми; после переворота место 0 снова лучшее |

## 10. Крайний класс `_extreme_class` (строки 182–197)

```python
if len(idxs) <= 1:
    return list(idxs)
lam1, beats = _cut(credibility, idxs)
qual = {index: 0 for index in idxs}
for left in idxs:
    for right in idxs:
        if left != right and (left, right) in beats:
            qual[left] += 1
            qual[right] -= 1
target = max(qual.values()) if direction == "down" else min(qual.values())
chosen = [index for index in idxs if abs(qual[index] - target) < 1e-9]
internal = any((left, right) in beats for left in chosen for right in chosen if left != right)
if internal and len(chosen) < len(idxs) and depth < 16:
    return _extreme_class(credibility, chosen, direction, depth + 1)
return chosen
```

| Строка | Формула / правило |
|---|---|
| `len <= 1` | один формат — это и есть класс, срез не нужен |
| `_cut` | кто кого превосходит на текущем срезе |
| `qual[left] += 1` | \(a\) превосходит кого-то: плюс к \(Q(a)\) |
| `qual[right] -= 1` | кого-то превзошли: минус к \(Q\) |
| `max` / `min` | нисходящая берёт максимум \(Q\), восходящая — минимум |
| `abs(...)<1e-9` | одинаковая квалификация = один класс, не два из‑за float |
| `internal` | внутри выбранных есть превосходство |
| рекурсия | постановка: группу разбирают тем же правилом, наружу выходит только крайний класс |
| `len(chosen) < len(idxs)` | если «крайние» — это все, делить некого: это класс безразличия |
| `depth < 16` | предохранитель от зацикливания; на 6 форматах глубина крошечная |

## 11. Срез `_cut` (строки 200–215)

```python
vals = [credibility[i][j] for i in idxs for j in idxs if i != j]
lam0 = max(vals) if vals else 0.0
limit = lam0 - s_threshold(lam0)
below = [value for value in vals if value < limit - 1e-12]
lam1 = max(below) if below else 0.0
...
if direct > lam1 + 1e-12 and direct > reverse + s_threshold(direct) - 1e-12:
    beats.add((i, j))
```

| Строка | Формула |
|---|---|
| `if i != j` | диагональ в \(\lambda_0\) не входит |
| `lam0 = max(vals)` | \(\lambda_0\) |
| `limit = lam0 - s(lam0)` | граница «строго меньше \(\lambda_0 - s(\lambda_0)\)» |
| `lam1 = max(below)` или `0` | \(\lambda_1\) |
| `direct > lam1` | \(\sigma(a,b)>\lambda_1\) |
| `direct > reverse + s(direct)` | \(\sigma(a,b)>\sigma(b,a)+s(\sigma(a,b))\) |
| `beats.add((i,j))` | \(a\) превосходит \(b\) на этом срезе |

Два допуска `1e-12` снова только про float: равенство порогу не должно случайно стать «строго больше».

## 12. Места и отношение пары (строки 218–243)

```python
def _places(groups):
    place = {}
    for index, group in enumerate(groups, start=1):
        for key in group:
            place[key] = index
    return place
```

Номер места — номер класса, с 1. Все ключи одного класса получают **один** номер. Это и есть «безразличные не получают разные номера».

```python
if ad == bd and au == bu:
    return PairRelation(a, b, "indifference")
a_better = ad <= bd and au <= bu and (ad < bd or au < bu)
b_better = bd <= ad and bu <= au and (bd < ad or bu < au)
if a_better:
    return PairRelation(a, b, "a_preferred")
if b_better:
    return PairRelation(a, b, "b_preferred")
return PairRelation(a, b, "incomparable")
```

| Условие | Слова постановки |
|---|---|
| места равны в обеих дистилляциях | безразличие |
| место \(a\) не хуже в обеих и лучше хотя бы в одной | \(a\) строго предпочтительнее. Меньший номер = лучше, поэтому `<=` |
| то же для \(b\) | \(b\) строго предпочтительнее |
| иначе | одна дистилляция за \(a\), другая за \(b\) — несравнимость |

```python
def _same_partition(left, right):
    if len(left) != len(right):
        return False
    return all(set(a) == set(b) for a, b in zip(left, right))
```

Сравнивают множества внутри класса, не порядок имён в списке.  
Совпали и число мест, и состав каждого места — дистилляции согласны, можно рисовать один предпорядок.

---

# Часть IV. Как это выглядит на проверочном примере

Веса \(w_k=1/8\). Пороги выгод: \(q=1,\; p=3,\; v=6\).  
Перегруз: \(q=1,\; p=2,\; v=4\).

Горячая виньяса против йога-нидры по перегрузу (затраты):

\[
\delta = 8 - 1 = 7 \ge v = 4 \Rightarrow d = 1.
\]

Поэтому `_credibility` сразу возвращает \(\sigma=0\) и имя критерия «Риск перегруза».  
Низкая цена виньясы в сумму согласия может войти, но до произведения дело не доходит: вето уже обнулило пару.

Две дистилляции на этих данных совпадают. `classes` получается таким:

1. йога-нидра;
2. утренняя хатха, восстановительная, короткая практика дома — один класс, `indifference`;
3. аэройога;
4. горячая виньяса.
