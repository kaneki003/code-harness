"""Recursive Fibonacci."""


def fib(n: int) -> int:
    """Return the n-th Fibonacci number using plain recursion."""
    if n < 0:
        raise ValueError("n must be non-negative")
    if n <= 1:
        return n
    return fib(n - 1) + fib(n - 2)


def main() -> None:
    terms = 10
    for i in range(terms):
        print(f"fib({i}) = {fib(i)}")


if __name__ == "__main__":
    main()
