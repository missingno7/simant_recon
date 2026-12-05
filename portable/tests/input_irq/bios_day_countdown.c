/* Actual countdown adapter across midnight; no SDL/game initialization. */
#include "portable/whole_program/platform/sdl3/m1b73_application_input.h"
#include <assert.h>
#include <stdio.h>

uint16_t tmr_countdown;

PortableInputTimeStatus portable_input_time_host_refresh_service(
    PortableInputTimeHost *binding, const char *service)
{
    (void)binding;
    (void)service;
    return PORTABLE_INPUT_TIME_OK; /* The fixture explicitly delivers each IRQ. */
}

int main(void)
{
    SimTimingClock bios;
    PortableM1B73SdlApplicationInput input = {0};
    uint16_t remaining;
    assert(sim_timing_clock_init_bios_day(&bios,14318180,12)==SIM_TIMING_OK);
    bios.tick_count = SIM_TIMING_BIOS_TICKS_PER_DAY - 1;
    input.bound = 1;
    input.bios_clock = &bios;
    assert(portable_m1b73_source_countdown_set(&input,20)==PORTABLE_M1B73_APP_INPUT_OK);
    sim_timing_deliver_ticks(&bios,1);
    assert(bios.tick_count==0 && bios.bios_midnight_flag==1);
    assert(portable_m1b73_source_countdown_get(&input,&remaining)==PORTABLE_M1B73_APP_INPUT_OK);
    assert(remaining==15);
    assert(portable_m1b73_source_countdown_get(&input,&remaining)==PORTABLE_M1B73_APP_INPUT_OK);
    assert(remaining==15); /* Polls aren't ticks. */
    sim_timing_deliver_ticks(&bios,2);
    assert(portable_m1b73_source_countdown_get(&input,&remaining)==PORTABLE_M1B73_APP_INPUT_OK);
    assert(remaining==5);
    sim_timing_deliver_ticks(&bios,1);
    assert(portable_m1b73_source_countdown_get(&input,&remaining)==PORTABLE_M1B73_APP_INPUT_OK);
    assert(remaining==0);
    puts("PASS: actual countdown decrements five per IRQ across BIOS midnight");
    return 0;
}
