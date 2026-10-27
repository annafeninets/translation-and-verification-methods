/** Пример драйвера для запуска сгенерированных static-методов. */
public class Driver {
    public static void main(String[] args) {
        System.out.println("sum_to(5) = " + Main.sum_to(5));
        System.out.println("gcd(48,18) = " + Main.gcd(48, 18));
        System.out.println("fact(5) = " + Main.fact(5));
        System.out.println("collatz(7) = " + Main.collatz(7));
    }
}
