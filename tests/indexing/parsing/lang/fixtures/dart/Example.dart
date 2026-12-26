/// Top-level doc comment.
int add(int a, int b) {
  // Comment inside body.
  return a + b;
}

abstract class Base {
  int compute(int x);
}

class Calculator extends Base {
  final int factor;

  Calculator(this.factor) {
    print(factor);
  }

  int get current => factor;

  set current(int value) {
    print(value);
  }

  factory Calculator.unit() => Calculator(1);

  @override
  int compute(int x) => x * factor;
}

Future<int> process(int limit) async {
  int localStep(int n) {
    if (n > 0) {
      return n - 1;
    } else if (n == 0) {
      return 0;
    } else {
      return -n;
    }
  }

  final arrow = (int v) => v * 2;
  final blockClosure = (int v) async {
    for (var i = 0; i < v; i++) {
      print(i);
    }
    return v;
  };

  while (limit > 0) {
    limit--;
  }

  do {
    limit++;
  } while (limit < 2);

  try {
    return localStep(limit);
  } on FormatException catch (e) {
    print(e);
    return 0;
  } catch (e, s) {
    print(s);
    return -1;
  } finally {
    print(arrow(1));
  }
}

String describe(int code) {
  switch (code) {
    case 1:
      return "one";
    default:
      return "other";
  }
}
