; Reads BIOS ticks and keyboard state and installs a Ctrl-Break hook. The same module contains a
; byte swapping copy helper.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 1F58; complete original translation unit.
; Windows: none (DOS only), based on the platform-specific code or DOS release data.
; Build profile: masm510; /Mx.
;
; Root code frame 1F58, linear 1F586-1F668.
; Genuine assembly: BIOS data area and interrupt-vector access through ES=0, int 16h,
; cli/sti around the vector swap, xchg with memory, frameless procs (rules ASM-1, ASM-2).

_DATA	segment word public 'DATA'
	extrn	_kbd_clear_numlock_on_poll:byte
; bios_helpers returns or exchanges this key with callers and moves it through
; the second pending slot when queuing a key. DOS: root:1F58:0038
; kbd_poll_bios_key, root:1F58:005A kbd_read_bios_char, root:1F58:007F
; kbd_unread_char.
_kbd_pending_key		dw	0		; pending key (scan code in AH, 80h = pushed back)
; bios_helpers exchanges this word with the first pending key during insertion
; and consumption. DOS: root:1F58:005A kbd_read_bios_char, root:1F58:007F
; kbd_unread_char.
_kbd_second_pending_key		dw	0		; second pending key
; bios_helpers saves INT 23h's BX here and restores it via DOS
; interrupt-vector service, paired with the next segment word. DOS:
; root:1F58:00A1 kbd_restore_ctrl_break_vector, root:1F58:00B8
; kbd_install_ctrl_break_vector.
_dos_saved_int23_offset		dw	0		; saved INT 23h vector (offset, segment)
; bios_helpers saves INT 23h's returned segment here and restores it together
; with the preceding offset. DOS: root:1F58:00A1
; kbd_restore_ctrl_break_vector, root:1F58:00B8 kbd_install_ctrl_break_vector.
_dos_saved_int23_segment		dw	0
_DATA	ends
DGROUP	group	_DATA

	extrn	_atexit:far

KBD_TEXT	segment word public 'CODE'
	assume	cs:KBD_TEXT, ds:DGROUP

	public	_timer_bios_tick_count
	public	_input_return_zero
	public	_mem_exchange_byte_ranges
	public	_kbd_poll_bios_key
	public	_kbd_read_bios_char
	public	_kbd_unread_char
	public	_kbd_read_key_code
	public	_kbd_restore_ctrl_break_vector
	public	_kbd_install_ctrl_break_vector

; Reads and returns the BIOS data-area tick counter as a 32-bit value. The recorded static call
; path contains no S/R draw or SaveRec write.
_timer_bios_tick_count	proc	far
	xor ax, ax
	mov es, ax
	mov ax, word ptr es:[46Ch]
	mov dx, word ptr es:[46Eh]
	retf
_timer_bios_tick_count	endp

; Returns zero for a compatibility callback that requires no input result. The recorded static
; call path contains no S/R draw or SaveRec write.
_input_return_zero	proc	far
	xor ax, ax
	retf
_input_return_zero	endp

; Swaps the requested number of bytes between two far memory ranges. The recorded static call path
; contains no S/R draw or SaveRec write.
_mem_exchange_byte_ranges	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	push di
	mov cx, word ptr [bp+0Eh]
	and cx, cx
	je L0033
	les di, dword ptr [bp+6]
	lds si, dword ptr [bp+0Ah]
L002A:
	mov al, byte ptr es:[di]
	xchg byte ptr [si], al
	stosb
	inc si
	loop L002A
L0033:
	pop di
	pop si
	pop ds
	pop bp
	retf
_mem_exchange_byte_ranges	endp

; Returns a pending or currently available BIOS key state and clears Num Lock when the emulation
; flag requests it. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_poll_bios_key	proc	far
	mov ax, word ptr _kbd_pending_key
	and ax, ax
	jne L0047
	inc ah
	int 16h
	jne L0047
	xor ax, ax
L0047:
	cmp byte ptr _kbd_clear_numlock_on_poll, 0
	je L0059
	xor bx, bx
	mov es, bx
	and word ptr es:[417h], not NumLockState
L0059:
	retf
_kbd_poll_bios_key	endp

; Reads a BIOS character, preserving an extended scan code in the pending-key slots for the next
; read. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_read_bios_char	proc	far
	mov ax, word ptr _kbd_pending_key
	and ax, ax
	jne L0072
	xor ah, ah
	int 16h
	and al, al
	jne L0070
	mov al, ah
	mov word ptr _kbd_pending_key, ax
	xor al, al
L0070:
	cbw
	retf
L0072:
	xor ah, ah
	xor cx, cx
	xchg word ptr _kbd_second_pending_key, cx
	mov word ptr _kbd_pending_key, cx
	retf
_kbd_read_bios_char	endp

; Pushes one character back into the two-word BIOS-key buffer, preserving the scan-code marker
; used by the next read. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_unread_char	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	mov ah, 80h
	xchg word ptr _kbd_pending_key, ax
	mov word ptr _kbd_second_pending_key, ax
	pop bp
	retf
_kbd_unread_char	endp

; Returns the next BIOS key code, using the scan-code byte when the first read is an extended-key
; marker. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_read_key_code	proc	far
	call far ptr _kbd_read_bios_char
	and ax, ax
	jne L00A0
	call far ptr _kbd_read_bios_char
	mov ah, 8
L00A0:
	retf
_kbd_read_key_code	endp

; Restores the saved INT 23h Ctrl-Break vector. The recorded static call path contains no S/R draw
; or SaveRec write.
_kbd_restore_ctrl_break_vector	proc	far
	cli
	xor ax, ax
	mov es, ax
	mov ax, word ptr _dos_saved_int23_offset
	mov dx, word ptr _dos_saved_int23_segment
	mov word ptr es:[8Ch], ax
	mov word ptr es:[8Eh], dx
	sti
	retf
_kbd_restore_ctrl_break_vector	endp

; Installs the supplied INT 23h handler, saves the previous vector, and registers its restore
; routine with atexit. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_install_ctrl_break_vector	proc	far
	push bp
	mov bp, sp
	cli
	les bx, dword ptr [bp+6]
	mov dx, es
	xor ax, ax
	mov es, ax
	xchg word ptr es:[8Ch], bx
	xchg word ptr es:[8Eh], dx
	mov word ptr _dos_saved_int23_offset, bx
	mov word ptr _dos_saved_int23_segment, dx
	push cs
	assume	ds:KBD_TEXT
	lea bx, _kbd_restore_ctrl_break_vector
	assume	ds:DGROUP
	push bx
	call far ptr _atexit
	add sp, 4
	sti
	pop bp
	retf
_kbd_install_ctrl_break_vector	endp

KBD_TEXT	ends

NumLockState	equ	20h		; BIOS keyboard flag byte 0040:0017, bit 5

	end
