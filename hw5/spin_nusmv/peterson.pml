/*
 * HW5 — Алгоритм Петерсона (взаимное исключение двух процессов)
 * Вариант: корректный (peterson)
 *
 * Состояние: pc0, pc1 ∈ {idle=0, L1=1, L2=2, wait=3, CS=4}
 *            flag0, flag1 ∈ {0,1}
 *            turn ∈ {0,1}
 *
 * Запуск:
 *   spin -a peterson.pml
 *   gcc -o pan pan.c
 *   ./pan -a -N mutex          # safety
 *   ./pan -a -N no_starve0     # liveness (нужен acceptance)
 *   ./pan -a -N inv_flag0
 *
 * Или одной командой (Spin ≥ 6):
 *   spin -run -a -N mutex peterson.pml
 */

#define NPROC 2

/* Программные счётчики */
byte pc[NPROC];          /* 0=idle, 1=L1, 2=L2, 3=wait, 4=CS */
bool flag[NPROC];
byte turn;               /* 0 или 1 */

/* Атомарные предикаты для LTL */
#define crit0   (pc[0] == 4)
#define crit1   (pc[1] == 4)
#define try0    (pc[0] >= 1 && pc[0] <= 3)
#define try1    (pc[1] >= 1 && pc[1] <= 3)
#define wait0   (pc[0] == 3)
#define wait1   (pc[1] == 3)
#define flag0   (flag[0] == 1)
#define flag1   (flag[1] == 1)
#define turn0   (turn == 0)
#define turn1   (turn == 1)

/* ---------- Процесс ---------- */
proctype P(byte i)
{
    byte j = 1 - i;      /* другой процесс */

    do
    :: /* idle → L1: хочу войти */
       (pc[i] == 0) ->
            pc[i] = 1

    :: /* L1 → L2: поднимаем флаг */
       (pc[i] == 1) ->
            flag[i] = 1;
            pc[i] = 2

    :: /* L2 → wait: уступаем очередь */
       (pc[i] == 2) ->
            turn = j;
            pc[i] = 3

    :: /* wait → CS: условие входа */
       (pc[i] == 3 && (flag[j] == 0 || turn == i)) ->
            pc[i] = 4

    :: /* CS → idle: выходим, опускаем флаг */
       (pc[i] == 4) ->
            flag[i] = 0;
            pc[i] = 0
    od
}

/* ---------- Инициализация ---------- */
init {
    atomic {
        pc[0] = 0; pc[1] = 0;
        flag[0] = 0; flag[1] = 0;
        turn = 0;
    }
    run P(0);
    run P(1);
}

/* ================================================================
 * LTL-свойства
 * ================================================================ */

/* S1. Взаимное исключение (safety) */
ltl mutex {
    [] !(crit0 && crit1)
}

/* S2. В КС флаг обязательно поднят */
ltl inv_flag0 {
    [] (crit0 -> flag0)
}

ltl inv_flag1 {
    [] (crit1 -> flag1)
}

/* S3. Если P0 в КС, а P1 ждёт — turn принадлежит P0 */
ltl inv_turn {
    [] ((crit0 && wait1) -> turn0)
}

/* L1. Отсутствие голодания P0 (response / liveness)
 *    Требует справедливости (weak fairness).
 *    В Spin: ./pan -a -f  или  -N no_starve0 с acceptance
 */
ltl no_starve0 {
    [] (try0 -> <> crit0)
}

ltl no_starve1 {
    [] (try1 -> <> crit1)
}

/* Дополнительно: когда-нибудь кто-то войдёт в КС */
ltl progress {
    [] <> (crit0 || crit1)
}
