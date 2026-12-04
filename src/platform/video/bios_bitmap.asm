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
_gfx_row_scratch		db	128 dup (0)	; scratch bitmap row buffer
_gfx_text_pen_x		dw	0		; text pen x, y
_gfx_text_pen_y		dw	0
_gfx_secondary_font		dd	0		; font objects
_gfx_primary_font_offset		dw	0
_gfx_primary_font_segment		dw	0
_gfx_screen_bitmap_offset		dw	0		; screen bitmap (DGROUP:0 until the driver sets it)
_gfx_screen_bitmap_segment		dw	DGROUP
_gfx_video_segment		dw	0A000h		; video segment
_gfx_screen_width_pixels		dw	640		; screen width, height, bytes per row
_gfx_screen_height_pixels		dw	350
_gfx_screen_row_bytes		dw	80
		db	9 dup (0)
_gfx_left_edge_masks		db	0FFh, 7Fh, 3Fh, 1Fh, 0Fh, 07h, 03h, 01h, 00h	; left edge masks
_gfx_right_edge_masks		db	80h, 0C0h, 0E0h, 0F0h, 0F8h, 0FCh, 0FEh, 0FFh	; right edge masks
_gfx_raster_operation		dw	0
_gfx_cursor_draw_lock		dw	0
_gfx_active_font_offset		dw	0		; current font bitmap (far pointer)
_gfx_active_font_segment		dw	0
_gfx_font_glyph_stride		dw	0
_gfx_font_height_pixels		dw	0		; character cell height, width
_fontWidth		dw	8
__foreColor		db	0Fh		; pen colour
_gfx_foreground_high_byte		db	0
_gfx_background_colour		db	0
_gfx_background_high_byte		db	0
_gfx_fill_pattern		db	0		; fill pattern
_gfx_fill_pattern_offset		db	0
_gfx_clip_left_pixels	dw	0
_gfx_clip_right_pixels	dw	0
_gfx_blit_row_skip_bytes		dw	0
_gfx_blit_left_edge_mask		db	0
_gfx_blit_right_edge_mask		db	0
_gfx_blit_bit_shift		db	0
_gfx_blit_leading_byte_carry		db	0
		db	0
_gfx_mono_blit_span_bytes		db	0
_gfx_blit_source_row_bytes		dw	0
_gfx_empty_callback_pointer		dd	_gfx_empty_driver_callback	; empty driver entry
_gfx_callback_table_pointer		dd	_gfx_set_attributes_hook		; driver entry table (25 far pointers)
_gfx_screen_row_offsets		db	964 dup (0)
_gfx_colour_translation		db	0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15	; colour map
		; 16-byte fill patterns
_gfx_planar_fill_patterns	label	byte
		db	55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh, 55h, 55h, 0AAh, 0AAh
		db	0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h, 0BBh, 0BBh, 0DDh, 0DDh, 0EEh, 0EEh, 77h, 77h
		db	16 dup (0FFh)
		db	16 dup (0)
		db	10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h, 10h, 10h, 04h, 04h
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

_gfx_empty_driver_callback	proc	far
	retf
_gfx_empty_driver_callback	endp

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

_gfx_video_bios_ax	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	int 10h
	pop bp
	retf
_gfx_video_bios_ax	endp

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

_gfx_set_ega_palette	proc	far
	push bp
	mov bp, sp
	les dx, dword ptr [bp+6]
	mov ax, 1002h
	int 10h
	pop bp
	retf
_gfx_set_ega_palette	endp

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

_gfx_set_border_colour	proc	far
	push bp
	mov bp, sp
	mov ax, 1001h
	mov bh, byte ptr [bp+6]
	int 10h
	pop bp
	retf
_gfx_set_border_colour	endp

_gfx_get_bios_video_mode	proc	far
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	xor ah, ah
	retf
_gfx_get_bios_video_mode	endp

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
