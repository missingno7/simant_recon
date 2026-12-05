; Provides video BIOS operations and low level bitmap and text entry points. It includes palette
; and pen colour handling and accented character folding for the small font.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 1B4E; complete original translation unit.
; Windows: GR, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Root code frame 1B4E, linear 1B4EC-1B736.
; Genuine assembly: frameless register procs (xchg/stosw loops, rep movsw with DS swapped through ES),
; video BIOS int 10h wrappers, a fold table in the code segment read with cs:, push si; push di and
; push ds; push di saves (MSC saves DI first, rule ASM-2), pop bp without mov sp,bp (ASM-1).
;
; Descriptive symbol notes from DOS (names are ours):
; gfx_screen_row_offsets: Raster driver init fills word offsets for each screen row and bitmap
;   blitters index by doubled y.
; gfx_planar_fill_patterns: Planar rectangle fill indexes 16-byte pattern records here and
;   combines with the current colour.
; gfx_mono_fill_patterns: Monochrome fill paths index pattern bytes based here; static 16-byte
;   pattern records also extend the preceding pattern emission.
; gfx_select_small_font_hook: DGROUP:912C is a far callback slot in the 25-entry raster
;   interface.
; gfx_select_large_font_hook: DGROUP:9130 is a far callback slot in the 25-entry raster
;   interface.
; gfx_pattern_rect_hook: DGROUP:9138 is a far callback slot in the 25-entry raster interface.
; gfx_invert_rect_hook: DGROUP:913C is a far callback slot in the 25-entry raster interface.
; gfx_picture_size_hook: DGROUP:9140 is a far callback slot in the 25-entry raster interface.
; gfx_image_size_hook: DGROUP:9144 is a far callback slot in the 25-entry raster interface.
; gfx_put_picture_raw_hook: DGROUP:9150 is a far callback slot in the 25-entry raster interface.
; gfx_put_image_raw_hook: DGROUP:9158 is a far callback slot in the 25-entry raster interface.
; gfx_set_xor_hook: DGROUP:9160 is a far callback slot in the 25-entry raster interface.
; gfx_set_and_hook: DGROUP:9164 is a far callback slot in the 25-entry raster interface.
; gfx_set_copy_hook: DGROUP:9168 is a far callback slot in the 25-entry raster interface.
; gfx_draw_line_raw_hook: DGROUP:9170 is a far callback slot in the 25-entry raster interface.
; gfx_dither_rect_hook: DGROUP:9174 is a far callback slot in the 25-entry raster interface.
; gfx_restore_text_mode_hook: DGROUP:9178 is a far callback slot in the 25-entry raster
;   interface.
; gfx_put_cached_tile_hook: DGROUP:917C is a far callback slot in the 25-entry raster interface.
; gfx_set_raster_op_hook: DGROUP:9184 is a far callback slot in the 25-entry raster interface.
; gfx_foreground_high_byte: Byte immediately after _foreColor; word foreground setters and VGA8
;   image expansion access this as the other byte of the encoded foreground word.
; gfx_background_colour: Raster attribute setters store background colour here (byte for
;   planar/Tandy, word for mono/VGA8); window text/rectangle clearing reads it as int. Word
;   accesses span the following separately defined byte.
; gfx_background_high_byte: Byte following background colour low byte; VGA8 text/image expansion
;   loads it and word attribute setters include it.
; gfx_fill_pattern: Monochrome attribute setter stores encoded third argument as a word based
;   here; other callers combine the low byte with foreground colour for patterned fills. Word
;   spans the following pattern-offset byte.
; gfx_fill_pattern_offset: High byte of the mono pattern word (third attribute argument masked
;   by 70F0h), added to row-phase index before reading mono fill patterns.
; gfx_raster_operation: Raster setters store 0=COPY,8=AND,10h=OR,18h=XOR; driver set_raster_op
;   restores through that code.
; gfx_blit_row_skip_bytes: Mono/Tandy preparation reuses low byte while computing trims then
;   stores end-of-row skip; row helpers add its word to SI. VGA8 stores left+right trims as a
;   word. Scratch meaning is backend dependent, word/byte aliasing retained.
; gfx_blit_left_edge_mask: Mono/Tandy setup stores mask selected by left pixel phase; row
;   helpers merge only the covered edge bits/nibbles.
; gfx_blit_right_edge_mask: Mono/Tandy setup stores mask selected by right pixel phase; row
;   helpers preserve destination bits outside the edge.
; gfx_blit_bit_shift: Mono preparation stores x&7; Tandy stores (x&1)*4.
; gfx_blit_leading_byte_carry: Mono stores ((x&7)+(left_trim&7))>>3; Tandy stores the analogous
;   parity sum >>1. Added to destination/source row offsets and subtracted from byte counts;
;   word reads include the next separately zero byte.
; gfx_mono_blit_span_bytes: Mono row preparation stores clipped BL byte span here after
;   subtracting the leading phase carry; row and pattern loops restore their byte count from it.
; gfx_blit_source_row_bytes: Mono setup stores ceil(width/8) in low byte; Tandy packed setup
;   stores ceil(width/2). Shifted row converters use the low byte as source-byte count. Word
;   declared but byte writes preserved; no width-range guarantee.

_DATA	segment word public 'DATA'
	extrn	_gfx_put_picture_hook:byte
	extrn	_gfx_put_image_hook:byte
	extrn	_gfx_set_attributes_hook:byte
	public _gfx_row_scratch
	public _gfx_text_pen_x
	public _gfx_text_pen_y
	public _gfx_secondary_font
	public _gfx_primary_font_offset
	public _gfx_primary_font_segment
	public _gfx_screen_bitmap_offset
	public _gfx_screen_bitmap_segment
	public _gfx_video_segment
	public _gfx_screen_width_pixels
	public _gfx_screen_height_pixels
	public _gfx_screen_row_bytes
	public _gfx_left_edge_masks
	public _gfx_right_edge_masks
	public _gfx_raster_operation
	public _gfx_cursor_draw_lock
	public _gfx_active_font_offset
	public _gfx_active_font_segment
	public _gfx_font_glyph_stride
	public _gfx_font_height_pixels
	public _fontWidth
	public __foreColor
	public _gfx_foreground_high_byte
	public _gfx_background_colour
	public _gfx_background_high_byte
	public _gfx_fill_pattern
	public _gfx_fill_pattern_offset
	public _gfx_clip_left_pixels
	public _gfx_clip_right_pixels
	public _gfx_blit_row_skip_bytes
	public _gfx_blit_left_edge_mask
	public _gfx_blit_right_edge_mask
	public _gfx_blit_bit_shift
	public _gfx_blit_leading_byte_carry
	public _gfx_mono_blit_span_bytes
	public _gfx_blit_source_row_bytes
	public _gfx_empty_callback_pointer
	public _gfx_callback_table_pointer
	public _gfx_screen_row_offsets
	public _gfx_colour_translation
	public _gfx_planar_fill_patterns
	public _gfx_mono_fill_patterns
; mono, planar and sprite drawing routines load the address of this buffer for
; temporary row composition; its current assembly definition is 128 bytes.
; DOS: S00:31AD:0839 gfx_planar_mask_tile_to_screen, S00:31AD:1A8F
; gfx_planar_read_tile_plane, S00:31AD:1B49 gfx_planar_draw_life_320.
_gfx_row_scratch		db	128 dup (0)	; scratch bitmap row buffer
; gfx_put_fixed_font_chars stores the end x here and the next word as y;
; gfx_put_string_at_pen reads both. Existing two-word C views remain
; unchanged. DOS: S16:384C:01E1 AboutDialog, root:1B4E:0081
; gfx_put_fixed_font_chars, root:1B4E:00CE gfx_put_string_at_pen.
_gfx_text_pen_x		dw	0		; text pen x, y
; gfx_put_fixed_font_chars stores its y parameter here; gfx_put_string_at_pen
; pushes it before the x word. DOS: root:1B4E:0081 gfx_put_fixed_font_chars,
; root:1B4E:00CE gfx_put_string_at_pen, root:1FBD:0000 GPutStr.
_gfx_text_pen_y		dw	0
; font_setup loads resource 0x15 or 0x14 here depending on display mode;
; driver font selectors copy it into the active font pointer. DOS:
; S01:3126:01B2 gfx_mono_select_big_font, S02:3126:0079
; gfx_vga8_select_big_font, S03:3126:01DB gfx_tandy_select_big_font.
_gfx_secondary_font		dd	0		; font objects
; font_setup writes a far resource pointer starting here; mono/Tandy/VGA
; selectors load it with LES, while planar code reads this and the following
; word separately. DOS: S00:31AD:1AC4 gfx_planar_select_tiny_font,
; S01:3126:019A gfx_mono_select_small_font, S02:3126:005C
; gfx_vga8_select_small_font.
_gfx_primary_font_offset		dw	0
; planar_raster reads this word with the preceding offset and writes both into
; the current font pointer. DOS: S00:31AD:1AC4 gfx_planar_select_tiny_font.
_gfx_primary_font_segment		dw	0
; mono driver setup writes it and bitmap paths read it with the following
; segment word; the two words remain distinct registered objects. DOS:
; S01:3126:0000 gfx_mono_init_banked_640x400, S01:3126:007D
; gfx_mono_init_ega350_mono, S01:3126:010A gfx_mono_init_hercules.
_gfx_screen_bitmap_offset		dw	0		; screen bitmap (DGROUP:0 until the driver sets it)
; mono, planar, Tandy and VGA raster code load this word into ES before
; accessing the selected screen bitmap. DOS: S00:31AD:1AE7
; gfx_planar_init_320x200, S00:31AD:2AB4 gfx_planar_init_640x350,
; S00:31AD:2AE5 gfx_planar_init_640x480.
_gfx_screen_bitmap_segment		dw	DGROUP
; driver setup chooses A000, B800 or B000 and raster routines load this word
; into segment registers before screen access. DOS: S00:31AD:001C
; gfx_planar_dither_box_raw, S00:31AD:013A gfx_planar_pattern_box_raw,
; S00:31AD:0394 gfx_planar_invert_box_raw.
_gfx_video_segment		dw	0A000h		; video segment
; driver initialization sets the display width and text layout divides it by
; fontWidth; window and cursor bounds use the same value. DOS: S00:3126:04D8
; gfx_planar_map128_pack8, S00:3126:06A3 gfx_planar_map64_pack8, S00:31AD:1AE7
; gfx_planar_init_320x200.
_gfx_screen_width_pixels		dw	640		; screen width, height, bytes per row
; driver setup sets this height, text layout divides it by font height and
; display initialization copies it into screen rectangle bounds. DOS:
; S00:31AD:1AE7 gfx_planar_init_320x200, S00:31AD:2AE5
; gfx_planar_init_640x480, S01:3126:0000 gfx_mono_init_banked_640x400.
_gfx_screen_height_pixels		dw	350
; planar_raster repeatedly adds it to video offsets between scanlines and uses
; it to form row addresses; the initial assembly value is 80. DOS:
; S00:31AD:001C gfx_planar_dither_box_raw, S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw.
_gfx_screen_row_bytes		dw	80
		db	9 dup (0)
; raster paths index the descending FF,7F,...,00 sequence with an edge-bit
; position before combining boundary bytes. DOS: S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw,
; S00:31AD:0F56 gfx_planar_prepare_bitmap_row.
_gfx_left_edge_masks		db	0FFh, 7Fh, 3Fh, 1Fh, 0Fh, 07h, 03h, 01h, 00h	; left edge masks
; raster paths index the ascending 80,C0,...,FF sequence and combine it with
; left-edge masks for clipped spans. DOS: S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw,
; S00:31AD:0F56 gfx_planar_prepare_bitmap_row.
_gfx_right_edge_masks		db	80h, 0C0h, 0E0h, 0F0h, 0F8h, 0FCh, 0FEh, 0FFh	; right edge masks
; Raster setters store 0=COPY,8=AND,10h=OR,18h=XOR; driver set_raster_op
; restores through that code. Declared word, low byte used by backends and
; word saved/restored around cursor drawing.
_gfx_raster_operation		dw	0
; raster prologues increment it and epilogues decrement it; input_timer checks
; the byte before cursor work. DOS: S00:31AD:001C gfx_planar_dither_box_raw,
; S00:31AD:013A gfx_planar_pattern_box_raw, S00:31AD:0394
; gfx_planar_invert_box_raw.
_gfx_cursor_draw_lock		dw	0
; driver font selection writes this word and its following segment;
; gfx_put_fixed_font_char loads the pair with LES before adding character
; displacement. DOS: S00:31AD:166A gfx_planar_select_small_font, S00:31AD:168C
; gfx_planar_select_big_font, S00:31AD:1AC4 gfx_planar_select_tiny_font.
_gfx_active_font_offset		dw	0		; current font bitmap (far pointer)
; mono, planar, Tandy and VGA font selection write this word with the selected
; font segment. DOS: S00:31AD:166A gfx_planar_select_small_font, S00:31AD:168C
; gfx_planar_select_big_font, S00:31AD:1AC4 gfx_planar_select_tiny_font.
_gfx_active_font_segment		dw	0
; gfx_put_fixed_font_char multiplies this word by the character code before
; adding it to the active font pointer; driver selectors assign 6,8,14 or 24.
; DOS: S00:31AD:166A gfx_planar_select_small_font, S00:31AD:168C
; gfx_planar_select_big_font, S00:31AD:1AC4 gfx_planar_select_tiny_font.
_gfx_font_glyph_stride		dw	0
; font_FontHeight returns this word; fixed-font output pushes it as bitmap
; height and text/window layout uses it for vertical spacing. DOS:
; S00:31AD:166A gfx_planar_select_small_font, S00:31AD:168C
; gfx_planar_select_big_font, S00:31AD:1AC4 gfx_planar_select_tiny_font.
_gfx_font_height_pixels		dw	0		; character cell height, width
; Current fixed-font advance in pixels, initially 8; driver font
; selectors store 4 or 8 in its low byte. Fixed string width, bitmap text
; and window layout read the advance; some raster paths read the word.
_fontWidth		dw	8
; Foreground attribute low byte, initially 0Fh. Planar/Tandy setters
; write the byte; mono/VGA setters and window code also use a word view
; including gfx_foreground_high_byte. Meaning of the word is backend
; dependent.
__foreColor		db	0Fh		; pen colour
; Byte immediately after _foreColor; word foreground setters and VGA8 image
; expansion access this as the other byte of the encoded foreground word.
; Adjacent byte definition remains explicit.
_gfx_foreground_high_byte		db	0
; Raster attribute setters store background colour here (byte for
; planar/Tandy, word for mono/VGA8); window text/rectangle clearing reads it
; as int. Word accesses span the following separately defined byte.
_gfx_background_colour		db	0
; Byte following background colour low byte; VGA8 text/image expansion loads
; it and word attribute setters include it. No independent colour or buffer
; extent is claimed.
_gfx_background_high_byte		db	0
; Monochrome attribute setter stores encoded third argument as a word based
; here; other callers combine the low byte with foreground colour for
; patterned fills. Word spans the following pattern-offset byte.
_gfx_fill_pattern		db	0		; fill pattern
; High byte of the mono pattern word (third attribute argument masked by
; 70F0h), added to row-phase index before reading mono fill patterns. Separate
; byte spelling retained.
_gfx_fill_pattern_offset		db	0
; clip_rects assigns piece.left minus requested left; raster routines add it
; while positioning source pixels, and the input handler saves/restores it.
; DOS: S00:31AD:0D06 gfx_planar_put_picture_raw, S00:31AD:0F56
; gfx_planar_prepare_bitmap_row, S00:31AD:1213 gfx_planar_put_image_raw.
_gfx_clip_left_pixels	dw	0
; clip_rects assigns requested right minus piece.right; raster routines
; subtract it from the right edge, and the input handler saves/restores it.
; DOS: S00:31AD:0D06 gfx_planar_put_picture_raw, S00:31AD:0F56
; gfx_planar_prepare_bitmap_row, S00:31AD:1213 gfx_planar_put_image_raw.
_gfx_clip_right_pixels	dw	0
; Mono/Tandy preparation reuses low byte while computing trims then stores
; end-of-row skip; row helpers add its word to SI. VGA8 stores left+right
; trims as a word. Scratch meaning is backend dependent, word/byte aliasing
; retained.
_gfx_blit_row_skip_bytes		dw	0
; Mono/Tandy setup stores mask selected by left pixel phase; row helpers merge
; only the covered edge bits/nibbles. Per-call byte scratch, sometimes
; intersected with right mask for one-byte spans.
_gfx_blit_left_edge_mask		db	0
; Mono/Tandy setup stores mask selected by right pixel phase; row helpers
; preserve destination bits outside the edge. Per-call byte scratch.
_gfx_blit_right_edge_mask		db	0
; Mono preparation stores x&7; Tandy stores (x&1)*4. Row helpers use it as a
; bit shift when aligning source pixels to destination bytes.
_gfx_blit_bit_shift		db	0
; Mono stores ((x&7)+(left_trim&7))>>3; Tandy stores the analogous parity sum
; >>1. Added to destination/source row offsets and subtracted from byte
; counts; word reads include the next separately zero byte.
_gfx_blit_leading_byte_carry		db	0
		db	0
; Mono row preparation stores clipped BL byte span here after subtracting the
; leading phase carry; row and pattern loops restore their byte count from it.
; Per-call byte scratch.
_gfx_mono_blit_span_bytes		db	0
; Mono setup stores ceil(width/8) in low byte; Tandy packed setup stores
; ceil(width/2). Shifted row converters use the low byte as source-byte count.
; Word declared but byte writes preserved; no width-range guarantee.
_gfx_blit_source_row_bytes		dw	0
; gfx_reset_driver_callbacks loads this far pointer to
; gfx_empty_driver_callback and repeats it through the callback array. DOS:
; root:1B4E:0025 gfx_reset_driver_callbacks.
_gfx_empty_callback_pointer		dd	_gfx_empty_driver_callback	; empty driver entry
; gfx_reset_driver_callbacks fills the array at this pointer;
; gfx_install_driver_callbacks copies 50 words of driver entries into it. DOS:
; root:1B4E:0025 gfx_reset_driver_callbacks, root:1B4E:0165
; gfx_install_driver_callbacks.
_gfx_callback_table_pointer		dd	_gfx_set_attributes_hook		; driver entry table (25 far pointers)
; Raster driver init fills word offsets for each screen row and bitmap
; blitters index by doubled y. The registered byte array includes 964 bytes;
; no new capacity/ownership claim.
_gfx_screen_row_offsets		db	964 dup (0)
; ConvColor masks the supplied color to four bits, XLATs through this table
; and combines the translated nibble with the original upper bits. DOS:
; S00:31AD:1AE7 gfx_planar_init_320x200, S03:3126:0140 gfx_tandy_init_tandy,
; root:1B4E:000D ConvColor.
_gfx_colour_translation		db	0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15	; colour map
		; 16-byte fill patterns
; Planar rectangle fill indexes 16-byte pattern records here and combines with
; the current colour. pattern&15 selects a stride-16 record; row residues
; are 0,2,4,6, so the complete planar access view ends at byte 246.
; The mono label starts at byte 80 inside that view: the two names overlap.
; This is an access bound, not an original allocation-capacity claim.
_gfx_planar_fill_patterns	label	byte
		db	55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh
		db	0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h
		db	16 dup (0FFh)
		db	16 dup (0)
		db	10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h
; Monochrome fill paths index pattern bytes based here; static 16-byte pattern
; records also extend the preceding pattern emission. Physical object boundary
; not newly asserted.
_gfx_mono_fill_patterns		db	16 dup (0)
		db	44h, 44h, 22h, 22h, 11h, 11h, 88h, 88h, 44h, 44h, 22h, 22h, 11h, 11h, 88h, 88h
		db	55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh
		db	0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h
		db	16 dup (0FFh)
		db	44h, 44h, 00h, 00h, 11h, 11h, 00h, 00h, 44h, 44h, 00h, 00h, 11h, 11h, 00h, 00h
		db	0CCh, 0CCh, 0FFh, 0FFh, 0EEh, 0EEh, 0FFh, 0FFh, 0CCh, 0CCh, 0FFh, 0FFh, 0EEh, 0EEh, 0FFh, 0FFh
		db	77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh
		db	16 dup (0FFh)
		db	16 dup (0)
		db	55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh
		db	16 dup (0)
		db	44h, 44h, 22h, 22h, 11h, 11h, 88h, 88h, 88h, 88h, 44h, 44h, 22h, 22h, 11h, 11h
		db	0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h
		db	0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h
		db	16 dup (0FFh)
		db	9 dup (12h)
_DATA	ends
DGROUP	group	_DATA

	extrn	_GPutStr:far

VIDEO_TEXT	segment word public 'CODE'
	assume	cs:VIDEO_TEXT, ds:DGROUP

	public _gfx_empty_driver_callback
	public _ConvColor
	public _gfx_reset_driver_callbacks
	public _GPutPic
	public _GPutImg
	public _gfx_put_fixed_font_chars
	public _gfx_put_string_at_pen
	public _gfx_put_fixed_font_char
	public _gfx_video_bios_ax
	public _gfx_install_driver_callbacks
	public _gfx_set_dac_palette_inplace
	public _gfx_set_ega_palette
	public _gfx_set_dac_palette
	public _gfx_set_border_colour
	public _gfx_get_bios_video_mode
	public _gfx_set_bios_video_mode

; Returns without work; the video driver installs this shared empty routine in unused callback
; slots. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_empty_driver_callback	proc	far
	retf
_gfx_empty_driver_callback	endp

; Translates the low colour nibble through the active Tandy colour table while preserving the
; upper nibble. The recorded static call path contains no S/R draw or SaveRec write.
_ConvColor	proc	far
	push bp
	mov bp, sp
	lea bx, _gfx_colour_translation
	mov cx, word ptr [bp+6]
	mov al, cl
	and al, 0Fh
	xlat
	and cl, 0F0h
	or cl, al
	mov ax, cx
	pop bp
	retf
_ConvColor	endp

; Resets every graphics callback slot to the shared empty handler before installing a video
; driver. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_reset_driver_callbacks	proc	far
	push di
	les bx, dword ptr _gfx_empty_callback_pointer
	mov ax, es
	les di, dword ptr _gfx_callback_table_pointer
	mov cx, 19h
L0033:
	xchg bx, ax
	stosw
	xchg bx, ax
	stosw
	loop L0033
	pop di
	retf
_gfx_reset_driver_callbacks	endp

; Reads width and height from a bitmap header and dispatches its pixels to the active picture
; callback at (x,y). The recorded static call path contains no S/R draw or SaveRec write.
_GPutPic	proc	far
	push bp
	mov bp, sp
	les bx, dword ptr [bp+0Ah]
	mov ax, word ptr es:[bx]
	mov cx, word ptr es:[bx+2]
	push cx
	push ax
	push es
	add bx, 4
	push bx
	push word ptr [bp+8]
	push word ptr [bp+6]
	call dword ptr _gfx_put_picture_hook
	add sp, 0Ch
	pop bp
	retf
_GPutPic	endp

; Reads dimensions from an image header and dispatches its pixels to the active image callback at
; (x,y). The recorded static call path contains no S/R draw or SaveRec write.
_GPutImg	proc	far
	push bp
	mov bp, sp
	les bx, dword ptr [bp+0Ah]
	mov ax, word ptr es:[bx]
	mov cx, word ptr es:[bx+2]
	push cx
	push ax
	push es
	add bx, 4
	push bx
	push word ptr [bp+8]
	push word ptr [bp+6]
	call dword ptr _gfx_put_image_hook
	add sp, 0Ch
	pop bp
	retf
_GPutImg	endp

; Draws a zero-terminated fixed-width string through the active glyph callback and stores the
; resulting text-pen coordinates. The recorded static call path contains no S/R draw or SaveRec
; write.
_gfx_put_fixed_font_chars	proc	far
	push bp
	mov bp, sp
	push si
	push di
	mov di, word ptr [bp+6]
	push word ptr _gfx_font_height_pixels
	les si, dword ptr [bp+0Ah]
	mov bx, word ptr [bp+8]
	sub di, word ptr _fontWidth
L0097:
	mov al, byte ptr es:[si]
	inc si
	and al, al
	je L00BB
	cbw
	add di, word ptr _fontWidth
	js L0097
	push es
	push ax
	push word ptr [bp+8]
	push di
	call far ptr _gfx_put_fixed_font_char
	add sp, 6
	pop es
	cmp di, word ptr _gfx_screen_width_pixels
	jb L0097
L00BB:
	add di, word ptr _fontWidth
	mov word ptr _gfx_text_pen_x, di
	mov ax, word ptr [bp+8]
	mov word ptr _gfx_text_pen_y, ax
	pop ax
	pop di
	pop si
	pop bp
	retf
_gfx_put_fixed_font_chars	endp

; Draws the supplied string at the current graphics text pen through GPutStr. The recorded static
; call path contains no S/R draw or SaveRec write.
_gfx_put_string_at_pen	proc	far
	push bp
	mov bp, sp
	les bx, dword ptr [bp+6]
	push es
	push bx
	push word ptr _gfx_text_pen_y
	push word ptr _gfx_text_pen_x
	call far ptr _GPutStr
	add sp, 8
	pop bp
	retf
_gfx_put_string_at_pen	endp

; characters 80h-A7h folded to plain letters for the 6-pixel font
FoldTable	db	'cueaaaaceeeiiiAAEaAooouuyoucLYPfaiounNao'

; Locates the glyph in the active fixed-width font and draws it through the image callback;
; narrow-font high-bit characters use the fold table. The recorded static call path contains no
; S/R draw or SaveRec write.
_gfx_put_fixed_font_char	proc	far
	push bp
	mov bp, sp
	push si
	push di
	mov bx, word ptr _gfx_font_glyph_stride
	cmp bx, 6
	jne L0135
	test byte ptr [bp+0Ah], 80h
	je L0135
	mov cx, bx
	mov bx, word ptr [bp+0Ah]
	xor bh, bh
	mov al, byte ptr cs:[bx+FoldTable]
	mov byte ptr [bp+0Ah], al
	mov bx, cx
L0135:
	mov ax, bx
	mul byte ptr [bp+0Ah]
	les si, dword ptr _gfx_active_font_offset
	add si, ax
	push word ptr _gfx_font_height_pixels
	push word ptr _fontWidth
	push es
	push si
	push word ptr [bp+8]
	push word ptr [bp+6]
	call dword ptr _gfx_put_image_hook
	add sp, 0Ch
	pop di
	pop si
	pop bp
	retf
_gfx_put_fixed_font_char	endp

; Invokes BIOS video interrupt 10h with the supplied AX function and returns the BIOS result
; registers. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_video_bios_ax	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	int 10h
	pop bp
	retf
_gfx_video_bios_ax	endp

; Copies 25 far callback pointers from the selected driver table into the active graphics callback
; table. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_install_driver_callbacks	proc	far
	push ds
	push di
	mov ax, es
	les di, dword ptr _gfx_callback_table_pointer
	mov ds, ax
	mov cx, 32h
	rep movsw
	pop di
	pop ds
	retf
_gfx_install_driver_callbacks	endp

; Reduces the supplied 256-entry RGB palette components to DAC precision in place, then installs
; all 256 entries through BIOS. The recorded static call path contains no S/R draw or SaveRec
; write.
_gfx_set_dac_palette_inplace	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	lds si, dword ptr [bp+6]
	les di, dword ptr [bp+6]
	mov cx, 300h
L0186:
	lodsb
	shr al, 1
	shr al, 1
	stosb
	loop L0186
	les dx, dword ptr [bp+6]
	mov bx, 0
	mov cx, 100h
	mov ax, 1012h
	int 10h
	pop ds
	pop di
	pop si
	pop bp
	retf
_gfx_set_dac_palette_inplace	endp

; Passes the EGA palette entries to BIOS video function 1002h. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_set_ega_palette	proc	far
	push bp
	mov bp, sp
	les dx, dword ptr [bp+6]
	mov ax, 1002h
	int 10h
	pop bp
	retf
_gfx_set_ega_palette	endp

; Converts and installs the requested VGA DAC palette entries using BIOS video functions. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_set_dac_palette	proc	far
	push bp
	mov bp, sp
	sub sp, 33h
	push si
	push di
	push ds
	mov ax, ss
	mov es, ax
	cmp word ptr [bp+0Ah], 0
	jne L01C6
	mov word ptr [bp+0Ah], 100h
L01C6:
	cmp word ptr [bp+0Ah], 10h
	jne L01E4
	mov cx, 10h
	xor al, al
	lea di, [bp-31h]
L01D4:
	stosb
	inc al
	loop L01D4
	xor al, al
	stosb
	lea dx, [bp-31h]
	mov ax, 1002h
	int 10h
L01E4:
	lds si, dword ptr [bp+6]
	mov word ptr [bp-33h], 0
L01EC:
	lea di, [bp-31h]
	mov cx, word ptr [bp+0Ah]
	and cx, cx
	je L0221
	cmp cx, 10h
	jle L01FE
	mov cx, 10h
L01FE:
	sub word ptr [bp+0Ah], cx
	mov bx, cx
	add cx, cx
	add cx, bx
L0207:
	lodsb
	shr al, 1
	shr al, 1
	stosb
	loop L0207
	lea dx, [bp-31h]
	mov cx, bx
	mov bx, word ptr [bp-33h]
	add word ptr [bp-33h], cx
	mov ax, 1012h
	int 10h
	jmp L01EC
L0221:
	pop ds
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_set_dac_palette	endp

; Sets the BIOS display border colour from the supplied palette index. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_set_border_colour	proc	far
	push bp
	mov bp, sp
	mov ax, 1001h
	mov bh, byte ptr [bp+6]
	int 10h
	pop bp
	retf
_gfx_set_border_colour	endp

; Returns the current BIOS video mode byte from the BIOS data area. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_get_bios_video_mode	proc	far
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	xor ah, ah
	retf
_gfx_get_bios_video_mode	endp

; Sets the supplied BIOS video mode and returns the resulting mode byte from the BIOS data area.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_set_bios_video_mode	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	xor ah, ah
	int 10h
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	xor ah, ah
	pop bp
	retf
_gfx_set_bios_video_mode	endp

VIDEO_TEXT	ends
	end
