/*
 * HW5 — «Наивная» взаимная блокировка (нарушает mutual exclusion)
 * Порядок: сначала проверка чужого флага, потом поднятие своего.
 *
 * Запуск аналогичен peterson.pml
 */

#define NPROC 2

byte pc[NPROC];
bool flag[NPROC];
byte turn;               /* не используется, но оставляем для единообразия */

#define crit0   (pc[0] == 4)
#define crit1   (pc[1] == 4)
#define try0    (pc[0] >= 1 && pc[0] <= 3)
#define try1    (pc[1] >= 1 && pc[1] <= 3)
#define wait0   (pc[0] == 3)
#define wait1   (pc[1] == 3)
#define flag0   (flag[0] == 1)
#define flag1   (flag[1] == 1)
#define turn0   (turn == 0)

proctype P(byte i)
{
    byte j = 1 - i;

    do
    :: (pc[i] == 0) ->
            pc[i] = 1

    :: (pc[i] == 1) ->                 /* L1: ждём, пока чужой флаг опущен */
            if
            :: (flag[j] == 0) -> pc[i] = 2
            :: else -> skip            /* spin */
            fi

    :: (pc[i] == 2) ->                 /* L2: поднимаем флаг и сразу в CS */
            flag[i] = 1;
            pc[i] = 4

    :: (pc[i] == 4) ->
            flag[i] = 0;
            pc[i] = 0
    od
}

init {
    atomic {
        pc[0] = 0; pc[1] = 0;
        flag[0] = 0; flag[1] = 0;
        turn = 0;
    }
    run P(0);
    run P(1);
}

ltl mutex {
    [] !(crit0 && crit1)
}

ltl inv_flag0 {
    [] (crit0 -> flag0)
}

ltl no_starve0 {
    [] (try0 -> <> crit0)
}

ltl no_starve1 {
    [] (try1 -> <> crit1)
}
