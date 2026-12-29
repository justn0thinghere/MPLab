# Week 6 Testing

Prepared by: Saufi Husna  
API version: 1.3  
Tested commit: fbda841

## 1. API Testing

Tests were run from the project root in Ubuntu WSL.

```bash
python3 controller/tests/integration_check.py --lang c cpp --concurrency 4
python3 controller/tests/integration_check.py --lang java python javascript ruby --concurrency 4
python3 controller/tests/integration_check.py --lang php haskell prolog go --concurrency 4
```

| Languages | Passed | Failed |
|---|---:|---:|
| C, C++ | 17 | 0 |
| Java, Python, JavaScript, Ruby | 29 | 0 |
| PHP, Haskell, Prolog, Go | 22 | 7 |
| Total | 68 | 7 |

Test logs: [evidence/week6](evidence/week6/)

## 2. Go Issue

Go failed because the executor binary was missing.
The execute launcher runs ./executor, which must first be
built using go build. This step is missing from the Go README.

## 3. Integration Testing

Tested a C program through the MPLab playground.
The program successfully displayed Hello from C!

![Successful C execution](evidence/week6/website-c.png)

## 4. Assessment Testing

Created a C question called Add Two Numbers using the lecturer API.

![Question creation](evidence/week6/question-creation.png)

| Input | Expected output |
|---|---|
| 10 20 | 30 |
| 5 7 | 12 |

Correct solution:

```c
#include <stdio.h>
int main(void) {
    int a, b;
    scanf("%d %d", &a, &b);
    printf("%d\n", a + b);
    return 0;
}
```

Partial solution:

```c
#include <stdio.h>
int main(void) {
    printf("30\n");
    return 0;
}
```

Both solutions were tested using assess_question(1, code)
from services.assessment.service in Python.

| Test | Expected | Actual | Result |
|---|---|---|---|
| Correct solution | 10/10 | 10/10 | Pass |
| Partial solution | 5/10 | 5/10 | Pass |

![Correct solution](evidence/week6/assessment-correct.png)

![Partial solution](evidence/week6/assessment-partial.png)

## 5. Pending

- Retest Go.
- Test student submission and feedback.
