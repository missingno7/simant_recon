#include "m1b73_mouse.h"
#include "canonical_mouse_input_data.h"

#include <stdlib.h>
#include <string.h>

static PortableM1B73MouseProvider *active_mouse;

static int state_ready(const PortableM1B73MouseProvider *provider)
{
    const PortableM1B73MouseAsmState *s;
    if (provider == NULL || !provider->bound || provider->host == NULL ||
        provider->input_host == NULL || provider->state == NULL)
        return 0;
    s = provider->state;
    return s->cursor_drawn != NULL && s->cursor_event_pending != NULL &&
        s->cursor_update_lock != NULL && s->button_state != NULL &&
        s->x != NULL && s->y != NULL && s->cursor_width != NULL &&
        s->cursor_height != NULL && s->callback_count != NULL &&
        s->mouse_event_count != NULL && s->cursor_initialized != NULL &&
        s->saved_keyboard_flags != NULL && s->cursor_show_level != NULL &&
        s->hook_depth != NULL && s->mouse_mode != NULL &&
        s->cursor_image != NULL && s->cursor_mask != NULL &&
        provider->screen_width != NULL && provider->screen_height != NULL;
}

PortableM1B73MouseStatus portable_m1b73_mouse_bind(
    PortableM1B73MouseProvider *provider, Host *host,
    PortableInputTimeHost *input_host, PortableM1B73MouseAsmState *state,
    int16_t *screen_width, int16_t *screen_height,
    const PortableM1B73MouseServices *services)
{
    if (provider == NULL || host == NULL || input_host == NULL ||
        !input_host->bound || state == NULL || screen_width == NULL ||
        screen_height == NULL || services == NULL ||
        services->host_to_source == NULL || services->source_to_host == NULL)
        return PORTABLE_M1B73_MOUSE_BAD_ARGUMENT;
    if (active_mouse != NULL && active_mouse != provider)
        return PORTABLE_M1B73_MOUSE_INACTIVE;
    memset(provider, 0, sizeof(*provider));
    provider->host = host;
    provider->input_host = input_host;
    provider->state = state;
    provider->screen_width = screen_width;
    provider->screen_height = screen_height;
    provider->services = *services;
    provider->bound = 1;
    active_mouse = provider;
    return PORTABLE_M1B73_MOUSE_OK;
}

void portable_m1b73_mouse_unbind(PortableM1B73MouseProvider *provider)
{
    if (provider == NULL || provider != active_mouse)
        return;
    provider->event_mask = 0;
    provider->event_pump_active = 0;
    provider->bound = 0;
    active_mouse = NULL;
}

static PortableM1B73MouseProvider *require_mouse(void)
{
    if (!state_ready(active_mouse))
        abort();
    return active_mouse;
}

static PortableM1B73MouseStatus update_hotbox(
    PortableM1B73MouseProvider *provider, uint16_t query)
{
    PortableM1B73MouseAsmState *s = provider->state;
    uint32_t token = 0;
    int found;
    if (provider->services.hit_test == NULL)
        return PORTABLE_M1B73_MOUSE_PROVIDER_MISSING;
    found = provider->services.hit_test(provider->services.context,
        *s->x, *s->y, query, &token);
    if (found < 0)
        return PORTABLE_M1B73_MOUSE_PROVIDER_FAILED;
    s->active_hotbox_token = found != 0 ? token : 0;
    return PORTABLE_M1B73_MOUSE_OK;
}

static PortableM1B73MouseStatus render_cursor(
    PortableM1B73MouseProvider *provider, PortableM1B73CursorAction action)
{
    PortableM1B73MouseAsmState *s = provider->state;
    if (provider->services.render_cursor == NULL ||
        s->cursor_image == NULL || *s->cursor_image == NULL ||
        s->cursor_mask == NULL || *s->cursor_mask == NULL)
        return PORTABLE_M1B73_MOUSE_PROVIDER_MISSING;
    ++*s->cursor_update_lock;
    if (!provider->services.render_cursor(provider->services.context, action,
            *s->cursor_image, *s->cursor_mask, *s->cursor_width,
            *s->cursor_height, *s->x, *s->y)) {
        --*s->cursor_update_lock;
        return PORTABLE_M1B73_MOUSE_PROVIDER_FAILED;
    }
    --*s->cursor_update_lock;
    return PORTABLE_M1B73_MOUSE_OK;
}

static PortableM1B73MouseStatus hit_and_draw(
    PortableM1B73MouseProvider *provider, PortableM1B73CursorAction action)
{
    PortableM1B73MouseStatus status;
    if (action == PORTABLE_M1B73_CURSOR_SHOW) {
        status = update_hotbox(provider, UINT16_MAX);
        if (status != PORTABLE_M1B73_MOUSE_OK)
            return status;
    }
    return render_cursor(provider, action);
}

static PortableM1B73MouseStatus dispatch_selected_event(
    PortableM1B73MouseProvider *provider, uint16_t source_status)
{
    /* The application-owned queue service performs the exact source mask test
     * and dispatch. Smaller mouse-only controls may omit that unrelated owner. */
    if (provider->dispatch_queue == NULL)
        return PORTABLE_M1B73_MOUSE_OK;
    return provider->dispatch_queue(provider->dispatch_queue_context,
                                    source_status)
        ? PORTABLE_M1B73_MOUSE_OK : PORTABLE_M1B73_MOUSE_PROVIDER_FAILED;
}

static PortableM1B73MouseStatus run_mouse_callback(
    PortableM1B73MouseProvider *provider)
{
    PortableM1B73MouseAsmState *s = provider->state;
    PortableM1B73MouseStatus status;
    ++*s->mouse_event_count;
    if ((int8_t)*s->cursor_show_level <= 0)
        return PORTABLE_M1B73_MOUSE_OK;
    status = render_cursor(provider, PORTABLE_M1B73_CURSOR_HIDE);
    if (status != PORTABLE_M1B73_MOUSE_OK)
        return status;
    status = update_hotbox(provider, *s->button_state);
    if (status != PORTABLE_M1B73_MOUSE_OK)
        return status;
    status = render_cursor(provider, PORTABLE_M1B73_CURSOR_SHOW);
    if (status != PORTABLE_M1B73_MOUSE_OK)
        return status;
    *s->cursor_drawn = 0;
    return PORTABLE_M1B73_MOUSE_OK;
}

PortableM1B73MouseStatus portable_m1b73_mouse_update_cursor(
    PortableM1B73MouseProvider *provider)
{
    PortableM1B73MouseAsmState *s;
    PortableM1B73MouseStatus status;
    if (!state_ready(provider))
        return PORTABLE_M1B73_MOUSE_UNBOUND;
    s = provider->state;
    ++*s->callback_count; /* original 32-bit increment wraps naturally */
    *s->cursor_event_pending = 0;
    if (*s->cursor_show_level != 0)
        return PORTABLE_M1B73_MOUSE_OK;
    status = hit_and_draw(provider, PORTABLE_M1B73_CURSOR_SHOW);
    if (status != PORTABLE_M1B73_MOUSE_OK)
        return status;
    ++*s->cursor_show_level;
    *s->cursor_drawn = 0;
    return PORTABLE_M1B73_MOUSE_OK;
}

static int button_bit(uint8_t sdl_button)
{
    switch (sdl_button) {
    case 1: return 0x01; /* SDL left -> INT 33h left */
    case 3: return 0x02; /* SDL right -> INT 33h right */
    case 2: return 0x04; /* SDL middle -> INT 33h middle */
    default: return 0;
    }
}

static uint8_t event_mask_bit(const HostEvent *event)
{
    int bit = button_bit(event->button);
    if (event->kind == HOST_EVENT_MOUSE_MOVE)
        return UINT8_C(0x01);
    if (bit == 0)
        return 0;
    if (bit == 0x01)
        return event->kind == HOST_EVENT_MOUSE_DOWN ? UINT8_C(0x02) :
                                                       UINT8_C(0x04);
    if (bit == 0x02)
        return event->kind == HOST_EVENT_MOUSE_DOWN ? UINT8_C(0x08) :
                                                       UINT8_C(0x10);
    return event->kind == HOST_EVENT_MOUSE_DOWN ? UINT8_C(0x20) :
                                                   UINT8_C(0x40);
}

PortableM1B73MouseStatus portable_m1b73_mouse_consume_event(
    PortableM1B73MouseProvider *provider, const HostEvent *event)
{
    int16_t source_x, source_y;
    uint8_t buttons;
    uint8_t event_mask;
    int bit;
    if (!state_ready(provider) || event == NULL)
        return PORTABLE_M1B73_MOUSE_BAD_ARGUMENT;
    if (event->kind != HOST_EVENT_MOUSE_MOVE &&
        event->kind != HOST_EVENT_MOUSE_DOWN &&
        event->kind != HOST_EVENT_MOUSE_UP)
        return PORTABLE_M1B73_MOUSE_OK;
    if (!provider->services.host_to_source(provider->services.context,
            event->x, event->y, &source_x, &source_y))
        return PORTABLE_M1B73_MOUSE_PROVIDER_FAILED;
    /* mouse_initialize_driver installs INT33 functions 7/8 with inclusive limits
     * 0..gfx_screen_width_pixels-4 and 0..gfx_screen_height_pixels-4. SDL capture/letterboxing can deliver
     * positions outside the window while dragging. Apply the DOS driver
     * limits before its callback, not inside the canonical drag algorithm
     * or rasterizer. Keyboard-generated callbacks keep their own semantics. */
    if (*provider->screen_width < 4 || *provider->screen_height < 4)
        return PORTABLE_M1B73_MOUSE_BAD_ARGUMENT;
    if (source_x < 0) source_x = 0;
    if (source_y < 0) source_y = 0;
    if (source_x > *provider->screen_width - 4)
        source_x = (int16_t)(*provider->screen_width - 4);
    if (source_y > *provider->screen_height - 4)
        source_y = (int16_t)(*provider->screen_height - 4);
    buttons = provider->driver_buttons;
    bit = button_bit(event->button);
    if (event->kind == HOST_EVENT_MOUSE_DOWN)
        buttons = (uint16_t)(buttons | (uint16_t)bit);
    else if (event->kind == HOST_EVENT_MOUSE_UP)
        buttons = (uint16_t)(buttons & (uint16_t)~(uint16_t)bit);
    provider->driver_buttons = buttons;
    event_mask = event_mask_bit(event);
    if (!provider->event_pump_active || !(event_mask & provider->event_mask))
        return PORTABLE_M1B73_MOUSE_INACTIVE;
    return portable_m1b73_mouse_callback(provider, event_mask, buttons,
                                         source_x, source_y);
}

PortableM1B73MouseStatus portable_m1b73_mouse_callback(
    PortableM1B73MouseProvider *provider, uint8_t mask, uint8_t buttons,
    int16_t x, int16_t y)
{
    PortableM1B73MouseAsmState *s;
    PortableM1B73MouseStatus status;
    if (!state_ready(provider))
        return PORTABLE_M1B73_MOUSE_BAD_ARGUMENT;
    if (mouse_busy)
        return PORTABLE_M1B73_MOUSE_OK;
    ++mouse_busy;
    s = provider->state;
    *s->button_state = (uint16_t)(((uint16_t)mask << 8) | buttons);
    *s->x = x;
    *s->y = y;
    if ((int8_t)*s->cursor_show_level <= 0) {
        *s->cursor_drawn = 1;
    } else if (*s->cursor_update_lock != 0 || timer_busy ||
        (provider->display_busy != NULL && *provider->display_busy != 0)) {
        /* 0445 defers redraw under any of the three busy guards, while
         * preserving the callback dispatch below. */
        *s->cursor_drawn = 1;
    } else {
        status = run_mouse_callback(provider);
        if (status != PORTABLE_M1B73_MOUSE_OK) {
            --mouse_busy;
            return status;
        }
    }
    /* 0445 invokes mouse_event_near_callback after 04BB has shown the cursor. */
    status = dispatch_selected_event(provider, *s->button_state);
    --mouse_busy;
    return status;
}

void mouse_remove_absent_stub(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    /* This SDL backend never installs an IVT fallback, so the source's
     * conditional vector removal has nothing to mutate. */
    provider->fallback_stub_active = 0;
}

void mouse_initialize_driver(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    PortableM1B73MouseAsmState *s = provider->state;
    HostInputState input;
    int16_t host_x, host_y;
    int16_t source_x, source_y;
    if (*provider->screen_width <= 0 || *provider->screen_height <= 0 ||
        !portable_input_time_host_get_input_state(provider->input_host, &input))
        abort();
    /* Preserve the original assignments exactly: source mouse_x_pixels receives
     * gfx_screen_height_pixels/2 and mouse_y_pixels receives gfx_screen_width_pixels/2. */
    source_x = (int16_t)(*provider->screen_height / 2);
    source_y = (int16_t)(*provider->screen_width / 2);
    if (!provider->services.source_to_host(provider->services.context,
            source_x, source_y, &host_x, &host_y) ||
        !host_warp_pointer(provider->host, host_x, host_y))
        abort();
    *s->mouse_mode = 4; /* DOSBox-X INT 33h AX=24h reports type CH=4. */
    /* 0046 calls 09F7/09FF even before vector installation. The same 0445
     * callback publishes movement status and deferred redraw, not just x/y. */
    if (portable_m1b73_mouse_callback(provider, 1, (uint8_t)*s->button_state,
            source_x, source_y) != PORTABLE_M1B73_MOUSE_OK)
        abort();
    *s->cursor_initialized = 1;
}

void mouse_show_cursor(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    if (portable_input_time_host_refresh_clock(provider->input_host) !=
        PORTABLE_INPUT_TIME_OK || portable_m1b73_mouse_update_cursor(provider) !=
        PORTABLE_M1B73_MOUSE_OK)
        abort();
}

void mouse_refresh_cursor(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    if (portable_input_time_host_refresh_clock(provider->input_host) !=
        PORTABLE_INPUT_TIME_OK)
        abort();
    if (run_mouse_callback(provider) != PORTABLE_M1B73_MOUSE_OK)
        abort();
}

void mouse_set_cursor_bitmaps(char *image, char *mask)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    PortableM1B73MouseAsmState *s = provider->state;
    uint16_t width, height;
    if (provider->services.cursor_header == NULL || image == NULL ||
        mask == NULL || !provider->services.cursor_header(
            provider->services.context, (const uint8_t *)image,
            (const uint8_t *)mask, &width, &height) || width == 0 || height == 0)
        abort();
    /* Source mouse_set_cursor_bitmaps stores its second stack argument ([bp+0Ah],
     * kind-7 one-plane data) at cursor_putimg_bitmap_pointer, then its first ([bp+6], kind-8
     * four-plane data) at cursor_putpic_bitmap_pointer. _0DA4 consumes those slots as AND then XOR. */
    *s->cursor_image = (const uint8_t *)mask;
    *s->cursor_mask = (const uint8_t *)image;
    *s->cursor_width = width;
    *s->cursor_height = height;
    if (*s->cursor_initialized != 0)
        *s->cursor_drawn = 1;
}

void mouse_set_mickey_ratio(int16_t ratio_x, int16_t ratio_y)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    provider->ratio_x = (uint16_t)ratio_x;
    provider->ratio_y = (uint16_t)ratio_y;
}

void input_install_hooks(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    PortableM1B73MouseAsmState *s = provider->state;
    uint8_t flags = portable_input_time_host_keyboard_flags(provider->input_host);
    *s->saved_keyboard_flags = (uint8_t)(flags & UINT8_C(0x20));
    *s->hook_depth = (uint8_t)(*s->hook_depth + 1u);
    provider->event_mask = UINT16_C(0x007f);
    provider->event_pump_active = 1;
    /* SDL event ingestion replaces the installed interrupt vectors; the
     * source scan and cursor projections run at that shared boundary. */
}

void input_remove_hooks(void)
{
    PortableM1B73MouseProvider *provider = require_mouse();
    PortableM1B73MouseAsmState *s = provider->state;
    uint8_t flags = portable_input_time_host_keyboard_flags(provider->input_host);
    flags = (uint8_t)((flags & (uint8_t)~UINT8_C(0x20)) |
                      *s->saved_keyboard_flags);
    portable_input_time_host_set_keyboard_flags(provider->input_host, flags);
    if (*s->hook_depth != 0)
        --*s->hook_depth;
    provider->event_mask = 0;
    provider->event_pump_active = 0;
    *s->cursor_initialized = 0;
}

/* Native semantic tracker device: no hit-box command is generated a second time.
 * The durable executor has already queued the original object transaction. */
void portable_m1b73_semantic_pointer(int x,int y,int down) {
    PortableM1B73MouseProvider *p=require_mouse();
    if(x<0)x=0;
    if(y<0)y=0;
    if(x>*p->screen_width-4)x=*p->screen_width-4;
    if(y>*p->screen_height-4)y=*p->screen_height-4;
    p->driver_buttons=(uint8_t)down;
    if(*p->state->x==x && *p->state->y==y && (*p->state->button_state&3)==down)return;
    if(portable_m1b73_mouse_callback(p,0,(uint8_t)down,(int16_t)x,(int16_t)y)!=PORTABLE_M1B73_MOUSE_OK)abort();
}
