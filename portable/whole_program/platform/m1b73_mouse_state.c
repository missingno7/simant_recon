#include "m1b73_mouse_state.h"

/* Native scalar owners lift the declarations from m1B73.asm. This keeps the
 * recovered field values and their source aliases in one storage location;
 * DOS interrupt-vector words and stacks are intentionally not allocated. */
extern uint8_t cursor_drawn_flag ;
extern uint8_t cursor_reshow_shift_state ;
extern uint8_t cursor_update_lock ;
extern uint8_t kbd_saved_bios_bit_20 ;
extern uint16_t cursor_alternate_rect_active ;
extern int16_t cursor_alternate_rect_left[4] ;
extern uint16_t cursor_drawn_left ;
extern uint16_t cursor_drawn_top ;
extern uint16_t cursor_drawn_bottom ;
extern uint16_t cursor_drawn_right ;
extern uint16_t cursor_bitmap_width ;
extern uint16_t cursor_bitmap_height ;
extern uint32_t mouse_show_call_count ;
extern uint32_t mouse_refresh_call_count ;
extern uint16_t mouse_cursor_initialized ;
extern uint8_t cursor_show_level ;
extern uint8_t kbd_pointer_suppressed ;
extern uint8_t mouse_driver_type ;
extern uint8_t input_hook_install_depth ;

/* These DGROUP fields are source-defined shared state from the native data
 * owner, initialized to BSS zero by the original program. */
extern uint16_t mouse_button_state ;
extern int16_t mouse_x_pixels ;
extern int16_t mouse_y_pixels ;

uint8_t portable_m1b73_g9120_low_byte(void)
{
    return ((const uint8_t *)&mouse_button_state)[0];
}

static const uint8_t *cursor_image;
static const uint8_t *cursor_mask;

PortableM1B73MouseAsmState portable_m1b73_mouse_asm_state = {
    &cursor_drawn_flag, &cursor_reshow_shift_state, &cursor_update_lock, &mouse_button_state, &mouse_x_pixels, &mouse_y_pixels,
    &cursor_drawn_left, &cursor_drawn_top, &cursor_drawn_right, &cursor_drawn_bottom, &cursor_bitmap_width, &cursor_bitmap_height,
    &mouse_show_call_count, &mouse_refresh_call_count, &mouse_cursor_initialized, &kbd_saved_bios_bit_20, &cursor_show_level, &input_hook_install_depth, &mouse_driver_type,
    &cursor_image, &cursor_mask, 0
};
