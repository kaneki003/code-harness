// Iterative Fibonacci.
#include <iostream>
#include <stdexcept>

long long fib(int n) {
    if (n < 0) {
        throw std::invalid_argument("n must be non-negative");
    }
    long long a = 0, b = 1;
    for (int i = 0; i < n; ++i) {
        long long next = a + b;
        a = b;
        b = next;
    }
    return a;
}

int main() {
    const int terms = 10;
    for (int i = 0; i < terms; ++i) {
        std::cout << "fib(" << i << ") = " << fib(i) << '\n';
    }
    return 0;
}
