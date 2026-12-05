/*
 * Provides the simulation random number generators and seed management. It combines an LFSR with
 * the C runtime generator and timing based seeding.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0093; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Zi.
 *
 * /Oe leaves unused BP homes for plain autos allocated to SI/DI in SGSRand,
 * SeedRRand and RRand. The Windows SetSRandSeed..SRand256 order supports
 * the grouping; the DOS unit adds three two-draw helpers and a dword reader at physical 0x46C0.
 * The LFSR uses feedback 0x1BF5 and a private seed; R uses C runtime rand().
 * SRand1..SRand256 have inline assembly, including dead mov dx,0 and flag
 * branches for which the C experiments did not produce the original form.
 */

extern unsigned long far TickCount(void);
extern void far srand(unsigned int seed);
extern int far rand(void);

int far SRand1(unsigned int range);
int far SRand2(void);
int far SRand128(void);

/* Private 16-bit state of the SRand LFSR (feedback 0x1BF5). */
static unsigned int simulation_lfsr_state;

/* Return the larger of two consecutive S(range) draws, advancing the original LFSR
 * twice; range must be nonzero. */
int far SGIRand(int range)
{
    int first;
    int second;

    first = SRand1(range);
    second = SRand1(range);
    if (second < first)
        return first;
    return second;
}

/* Return the smaller of two consecutive S(range) draws, advancing the original LFSR
 * twice; range must be nonzero. */
int far SGRand(int range)
{
    int first;
    int second;

    first = SRand1(range);
    second = SRand1(range);
    if (second > first)
        return first;
    return second;
}

/* Take two S(range) draws, retain their minimum, then one S(2) draw to choose its sign;
 * exactly three S advances, including a zero magnitude. */
int far SGSRand(int range)
{
    int first;
    int second;

    first = SRand1(range);
    second = SRand1(range);
    if (second > first)
        second = first;
    if (SRand2())
        second = -second;
    return second;
}

/* Store the low 16 bits as the live S LFSR state without advancing it; zero remains an
 * absorbing state. */
void far SetSRandSeed(int value)
{
    simulation_lfsr_state = value;
}

/* Return the live 16-bit S state widened unsigned to 32 bits without advancing it. */
unsigned long far GetSRandSeed(void)
{
    return simulation_lfsr_state;
}

/* Empty DOS entry: it neither accepts nor changes a seed and does not advance either
 * random stream. */
void far SetRRandSeed(void)
{
}

/* Reads 046Ch:0000h (physical 0x46C0); contents and ownership are unknown. */
unsigned long far GetRRandSeed(void)
{
    return *(unsigned long far *)0x046C0000L;
}

/* Replace S state with low16(TickCount) XOR 0x3751; seeding reads the software clock and
 * takes no random draw. */
void far SeedSRand(void)
{
    simulation_lfsr_state = (unsigned int)TickCount() ^ 0x3751;
}

/* Reseed S from TickCount, take one S(128) for a warm-up count, seed the CRT R generator
 * from a second low-word clock sample and discard count R values. Both live streams
 * change. */
void far SeedRRand(void)
{
    int count;
    int i;

    SeedSRand();
    count = SRand128();
    srand((unsigned int)TickCount());
    for (i = 0; i < count; i++)
        rand();
}

/* Advance the original CRT R LCG once, apply the DOS sign check and return its remainder
 * by limit; limit zero divides by zero. */
int far RRand(int limit)
{
    int value;

    value = rand();
    if (value < 0)
        value = -value;
    return value % limit;
}

/* Advance the 16-bit S LFSR once (left shift, feedback 0x1bf5 on old high bit) and
 * return unsigned remainder by range. Store the next state before division; range zero
 * traps. */
int far SRand1(unsigned int range)
{
    int result;

    _asm {
        mov dx, 0
        mov ax, simulation_lfsr_state
        shl ax, 1
        jnc done1
        xor ax, 1bf5h
    done1:
        mov simulation_lfsr_state, ax
        mov bx, range
        div bx
        mov ax, dx
        mov result, ax
    }
    return result;
}

#define SRAND_MASK(name, label, mask) \
int far name(void)                    \
{                                     \
    _asm { mov dx, 0 }                \
    _asm { mov ax, simulation_lfsr_state }             \
    _asm { shl ax, 1 }                \
    _asm { jnc label }                \
    _asm { xor ax, 1bf5h }            \
    _asm { label: mov simulation_lfsr_state, ax }      \
    _asm { and ax, mask }             \
}

/* Advance S once with the same LFSR recurrence as SRand1 and return the new low bit
 * (0..1). */
SRAND_MASK(SRand2, d2, 1)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low two bits
 * (0..3). */
SRAND_MASK(SRand4, d4, 3)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low three
 * bits (0..7). */
SRAND_MASK(SRand8, d8, 7)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low four
 * bits (0..15). */
SRAND_MASK(SRand16, d16, 0fh)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low five
 * bits (0..31). */
SRAND_MASK(SRand32, d32, 1fh)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low six bits
 * (0..63). */
SRAND_MASK(SRand64, d64, 3fh)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low seven
 * bits (0..127). */
SRAND_MASK(SRand128, d128, 7fh)
/* Advance S once with the same LFSR recurrence as SRand1 and return the new low eight
 * bits (0..255). */
SRAND_MASK(SRand256, d256, 0ffh)
