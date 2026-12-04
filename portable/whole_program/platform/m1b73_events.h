#ifndef SIMANT_WHOLE_PROGRAM_PLATFORM_M1B73_EVENTS_H
#define SIMANT_WHOLE_PROGRAM_PLATFORM_M1B73_EVENTS_H

#include "sdl3/input_time_host.h"

#include <stdint.h>

enum {
    PORTABLE_M1B73_EVENT_SLOTS = 7,
    PORTABLE_M1B73_EVENT_MAX_COUNT = 6
};

/* Eight consecutive 16-bit source Event words (16-byte DOS record). */
#include "portable/whole_program/types/input_queue.h"
typedef struct Event PortableM1B73Event;

typedef struct PortableM1B73Events {
    PortableInputTimeHost *input_host; /* borrowed shared event-queue owner */
    SimTimingClock *clock;             /* same application clock as TickCount */
    int16_t *source_capacity;            /* borrowed typed alias of input_event_ring_modulus */
    int16_t *source_count;               /* input_event_ring_state.r.left */
    int16_t *source_write_index;         /* input_event_ring_state.r.top */
    int16_t *source_read_index;          /* input_event_ring_state.r.right */
    uint8_t *source_shift_state;          /* m1B73 code-segment shift_state */
    PortableM1B73Event *source_records; /* borrowed DS:[input_event_buffer_offset] record span */
    uint16_t source_record_slots;
    uint8_t bound;
} PortableM1B73Events;

void portable_m1b73_events_init(PortableM1B73Events *events,
                                PortableInputTimeHost *input_host,
                                SimTimingClock *clock,
                                int16_t *source_capacity,
                                int16_t *source_count,
                                int16_t *source_write_index,
                                int16_t *source_read_index,
                                uint8_t *source_shift_state,
                                PortableM1B73Event *source_records,
                                uint16_t source_record_slots);
int portable_m1b73_events_bind(PortableM1B73Events *events);
void portable_m1b73_events_unbind(PortableM1B73Events *events);

/* Source input_enqueue_event register effects. The event's `what` word is untouched.
 * Fields receive BDA keyboard flags, BDA BIOS ticks, and AX/CX/DX/ES:BX;
 * source shift_state bit 7 is ORed into message bit 0 and can be cleared by
 * AX.AH bits 1 or 3. Returns 1 when enqueued, 0 when full. */
int portable_m1b73_event_enqueue_registers(PortableM1B73Events *events,
                                           uint16_t ax, uint16_t cx,
                                           uint16_t dx, uint16_t bx,
                                           uint16_t es);
uint16_t portable_m1b73_event_count(const PortableM1B73Events *events);
int16_t portable_m1b73_event_dequeue(PortableM1B73Events *events,
                                     PortableM1B73Event *event);

/* One-consumer host access. This polls the retained SDL queue owned by
 * PortableInputTimeHost and never reads SDL directly. */
int portable_m1b73_poll_host_event(PortableM1B73Events *events,
                                   HostEvent *event);
int portable_m1b73_poll_mouse(PortableM1B73Events *events,
                              HostInputState *state);

/* Original root m1B73 public entrypoints in the native whole-program lane. */
uint32_t TickCount(void);
int16_t input_event_count(void);
int16_t input_pop_event(void *event_record);
void timer_disable_tick_count(void);
void timer_enable_tick_count(void);
/* Native form of ASM's five stack words: BX, ES, AX, CX, DX. Four-word C
 * callsites are separate source domains and must opt into the explicit
 * command helper; it supplies a normalized DX=0 only because those callers'
 * reachable consumers ignore Event.v. */
void input_enqueue_event_args(int16_t bx, int16_t es, int16_t ax,
                 int16_t cx, int16_t dx);
void portable_m1b73_event_enqueue_four_word_command(
    int16_t bx, int16_t es, int16_t ax, int16_t cx, int16_t caller_word);

#endif
