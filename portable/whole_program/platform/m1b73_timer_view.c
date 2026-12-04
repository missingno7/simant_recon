#include "m1b73_timer_view.h"

#include <stddef.h>

#include "portable/whole_program/types/input_queue.h"
extern int16_t input_event_ring_modulus;

int portable_m1b73_get_source_timer_queue_view(
    PortableM1B73TimerQueueView *view)
{
    if (view == NULL)
        return 0;
    view->count = &input_event_ring_state.r.left;
    view->write_index = &input_event_ring_state.r.top;
    view->read_index = &input_event_ring_state.r.right;
    view->capacity = &input_event_ring_modulus;
    view->records = input_event_ring_state.records;
    view->record_slots = sizeof(input_queue) / sizeof(input_queue[0]);
    return 1;
}
