/* Synthetic fixtures for rt_climb_step. The Makefile extracts the helper verbatim
 * from runtime/hle/framepace.c next to this file, so the arithmetic under test is the
 * runtime's own, not a copy. Four direction representations of one wall-climb error;
 * no game data, no save, no generated code. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int env_int(const char *name, int def);
extern float g_frame_ratio;
float rt_climb_step(float v, float step);

int env_int(const char *name, int def) {
    const char *e = getenv(name);
    return e && *e ? atoi(e) : def;
}

static uint32_t bits(float f) {
    uint32_t u;
    memcpy(&u, &f, sizeof u);
    return u;
}

static int checks;

static void expect_bits(float got, float want, const char *what, const char *dir, float ratio) {
    if (bits(got) != bits(want)) {
        fprintf(stderr, "FAIL %s: dir=%s ratio=%.9g got=%08x want=%08x\n",
                what, dir, ratio, bits(got), bits(want));
        exit(1);
    }
    checks++;
}

int main(void) {
    /* The guest's 0.15f convergence step (DAT_71016a1108) and a synthetic per-update
     * position error; v is that error scaled by the guest's 30.0 frame factor. */
    const float step = 0.15f;
    const float err = 0.02f;
    /* Four direction branches on one climbable wall: +z, -z, +x, -x. Same magnitude,
     * so the effective climb speed must agree for all four. */
    const float dirs[4] = { 1.0f, -1.0f, 1.0f, -1.0f };
    const char *names[4] = { "+z", "-z", "+x", "-x" };
    /* 30 fps, 60 fps, 120 fps, 240 fps. */
    const float ratios[4] = { 1.0f, 0.5f, 0.25f, 0.125f };
    const float inv_ratios[4] = { 1.0f, 2.0f, 4.0f, 8.0f };
    int on = env_int("SAVAGEWIND_CLIMB_SPEED", 1) != 0;

    for (unsigned r = 0; r < 4; r++) {
        float speeds[4];
        for (unsigned d = 0; d < 4; d++) {
            float v = dirs[d] * err * 30.0f;
            g_frame_ratio = ratios[r];
            float got = rt_climb_step(v, step);
            float want = on ? v * step * ratios[r] : v * step;
            expect_bits(got, want, "helper value", names[d], ratios[r]);

            if (!on) {
                /* AC2: =0 restores the guest's v * step, bit for bit, every ratio. */
                expect_bits(got, v * step, "=0: guest v * step", names[d], ratios[r]);
            } else if (ratios[r] == 1.0f) {
                /* AC3: at 30 fps the compensated path is the guest's v * step. */
                expect_bits(got, v * step, "on: ratio 1 is guest v * step", names[d], ratios[r]);
            } else {
                /* AC4: 1/ratio updates per rendered frame, so the effective speed is the
                 * 30 fps value. The ratios are powers of two, so this stays exact. */
                expect_bits(got * inv_ratios[r], v * step,
                            "on: effective speed equals 30 fps", names[d], ratios[r]);
            }
            speeds[d] = fabsf(got);
        }
        /* AC1: equal effective climb speed for all four directions. */
        for (unsigned d = 1; d < 4; d++)
            expect_bits(speeds[d], speeds[0], "four directions equal speed", names[d], ratios[r]);
    }

    printf("climb step helper: PASS (%d checks, option %s)\n",
           checks, on ? "on (unset/=1)" : "off (=0)");
    return 0;
}
