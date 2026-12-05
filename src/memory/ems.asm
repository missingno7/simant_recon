; Wraps LIM EMS services for allocating, mapping and naming expanded memory pages. It detects
; the memory manager and establishes the page frame.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 195A; complete original translation unit.
; Windows: none (DOS only), based on the platform-specific code or DOS release data.
; Build profile: masm510; /Mx.
;
; Root module, code frame 195A, linear 195AC-19862 (LINK fill 00 at 19863).
;
; Genuine assembly.  MSC 6.00(AX) cannot produce this object: most procedures are
; frameless far procs that pass INT 67h results in registers; framed ones end with
; pop bp/retf and no mov sp,bp and save DS (push ds; push si) around lds; the device
; name "EMMXXXX0" is stored in the code segment and opened through DS=CS; the error
; exit is an int 3 followed by a far jump to Punt with an unreachable retf behind it.

DGROUP		group	_DATA

_DATA		segment word public 'DATA'
ems_error	db	'EMS Error', 0
		public	_ems_version
; allocator and database EMS initialization require version at least 0x40;
; editor diagnostics print this same value as EMS version. DOS: root:0250:012D
; edit_alloc_tile_ems, root:171C:0034 mem_init_ems_heap, root:195A:000C
; ems_query_version.
_ems_version	db	0		; EMM version (INT 67h/46h)
ems_active	db	0		; set once the page frame is set up
		public	_ems_page_frame_pointer
; database_ems derives its page buffer from it; ralloc extracts its segment
; and editor EMS tile upload/draw accesses offsets through it. DOS:
; root:0250:03B6 LoadTiles, root:0250:0721 edit_draw_life_and_ground_tile,
; root:0250:0915 edit_compose_life_tile.
_ems_page_frame_pointer	dd	0		; page frame (far pointer, offset 0)
		public	_ems_free_page_count
; database_ems subtracts reserved pages from it; editor diagnostics labels it
; free pages and checks that at least eight remain. DOS: root:0250:012D
; edit_alloc_tile_ems, root:171C:0034 mem_init_ems_heap, root:195A:0035
; ems_query_page_counts.
_ems_free_page_count	dw	0		; unallocated pages (INT 67h/42h)
		public	_ems_total_page_count
; the DOS editor prints this value with the literal total pages,
; distinguishing it from the adjacent free page count. DOS: root:0250:012D
; edit_alloc_tile_ems, root:195A:0035 ems_query_page_counts.
_ems_total_page_count	dw	0		; total pages
ems_mappable	dw	0		; mappable physical pages (INT 67h/58h)
ems_altmap	dw	0		; alternate map register save area size (INT 67h/5B02h)
ems_off_opt	db	'/E-', 0	; command-line switch that disables EMS
_DATA		ends

_DATA		segment
		extrn	__psp:word
_DATA		ends

		extrn	_Punt:far

EMS_TEXT	segment word public 'CODE'
		assume	cs:EMS_TEXT, ds:DGROUP

	public	_ems_query_version
	public	_ems_query_status
	public	_ems_query_page_frame
	public	_ems_query_page_counts
	public	_ems_allocate_pages
	public	_ems_map_page
	public	_ems_free_handle
	public	_ems_get_page_map
	public	_ems_set_page_map
	public	_ems_exchange_page_map
	public	_ems_query_page_map_size
	public	_ems_save_handle_map
	public	_ems_restore_handle_map
	public	_ems_map_multiple_pages
	public	_ems_map_multiple_segments
	public	_ems_move_region
	public	_ems_resize_handle
	public	_ems_query_mappable_count
	public	_ems_get_mappable_pages
	public	_ems_set_handle_name
	public	_ems_find_named_handle
	public	_ems_set_alternate_map
	public	_ems_get_alternate_map
	public	_ems_query_alternate_map_size
	public	_ems_allocate_alternate_map
	public	_ems_free_alternate_map
	public	_ems_detect_manager
	public	_ems_initialize
	public	_ems_fatal_error

; Calls EMS function 46h and stores the manager version when the status reports success. The
; recorded static call path contains no S/R draw or SaveRec write.
_ems_query_version	proc	far
	mov ah, 46h
	int 67h
	and ah, ah
	jne L0017
	mov _ems_version, al
L0017:
	retf
_ems_query_version	endp

; Returns the EMS manager status from INT 67h function 40h. The recorded static call path contains
; no S/R draw or SaveRec write.
_ems_query_status	proc	far
	mov ah, 40h
	int 67h
	retf
_ems_query_status	endp

; Queries the EMS page-frame segment through INT 67h and stores the frame pointer; an EMS error takes the fatal path.
_ems_query_page_frame	proc	far
	mov ah, 41h
	int 67h
	and ah, ah
	je L002A
	call far ptr _ems_fatal_error
L002A:
	mov word ptr _ems_page_frame_pointer, 0
	mov word ptr _ems_page_frame_pointer+2, bx
	retf
_ems_query_page_frame	endp

; Queries and stores the EMS free-page and total-page counts from INT 67h.
_ems_query_page_counts	proc	far
	mov ah, 42h
	int 67h
	and ah, ah
	je L0042
	call far ptr _ems_fatal_error
L0042:
	mov _ems_free_page_count, bx
	mov _ems_total_page_count, dx
	retf
_ems_query_page_counts	endp

; Allocates the requested number of EMS pages and returns the manager handle; manager errors are fatal.
_ems_allocate_pages	proc	far
	push bp
	mov bp, sp
	mov ah, 43h
	mov bx, word ptr [bp+6]
	int 67h
	and ah, ah
	je L005E
	call far ptr _ems_fatal_error
L005E:
	mov ax, dx
	pop bp
	retf
_ems_allocate_pages	endp

; Maps a logical EMS page to the requested physical page-frame slot; manager errors are fatal.
_ems_map_page	proc	far
	push bp
	mov bp, sp
	mov dx, word ptr [bp+6]
	mov ah, 44h
	mov al, byte ptr [bp+0Ah]
	mov bx, word ptr [bp+8]
	int 67h
	and ah, ah
	je L007B
	call far ptr _ems_fatal_error
L007B:
	pop bp
	retf
_ems_map_page	endp

; Releases an EMS allocation handle through INT 67h; manager errors are fatal.
_ems_free_handle	proc	far
	push bp
	mov bp, sp
	mov dx, word ptr [bp+6]
	mov ah, 45h
	int 67h
	and ah, ah
	je L0090
	call far ptr _ems_fatal_error
L0090:
	pop bp
	retf
_ems_free_handle	endp

; Writes the current EMS page-map representation into the caller?s buffer using function 4E00h.
; The recorded static call path contains no S/R draw or SaveRec write.
_ems_get_page_map	proc	far
	push bp
	mov bp, sp
	push di
	mov ax, 4E00h
	les di, dword ptr [bp+6]
	int 67h
	and ah, ah
	je L00A7
	call far ptr _ems_fatal_error
L00A7:
	xor al, al
	pop di
	pop bp
	retf
_ems_get_page_map	endp

; Installs the EMS page map supplied by the caller using function 4E01h. The recorded static call
; path contains no S/R draw or SaveRec write.
_ems_set_page_map	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	mov ax, 4E01h
	lds si, dword ptr [bp+6]
	int 67h
	and ah, ah
	je L00C2
	call far ptr _ems_fatal_error
L00C2:
	xor al, al
	pop si
	pop ds
	pop bp
	retf
_ems_set_page_map	endp

; Exchanges the current EMS map with the caller?s buffer using function 4E02h. The recorded static
; call path contains no S/R draw or SaveRec write.
_ems_exchange_page_map	proc	far
	push bp
	mov bp, sp
	push di
	push si
	push ds
	mov ax, 4E02h
	les di, dword ptr [bp+6]
	lds si, dword ptr [bp+0Ah]
	int 67h
	and ah, ah
	je L00E2
	call far ptr _ems_fatal_error
L00E2:
	xor al, al
	pop ds
	pop si
	pop di
	pop bp
	retf
_ems_exchange_page_map	endp

; Returns the EMS page-map buffer size reported by function 4E03h. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_query_page_map_size	proc	far
	mov ax, 4E03h
	int 67h
	and ah, ah
	je L00F7
	call far ptr _ems_fatal_error
L00F7:
	retf
_ems_query_page_map_size	endp

; Saves the current EMS map context for the supplied handle. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_save_handle_map	proc	far
	push bp
	mov bp, sp
	mov ah, 47h
	mov dx, word ptr [bp+6]
	int 67h
	and ah, ah
	je L010B
	call far ptr _ems_fatal_error
L010B:
	pop bp
	retf
_ems_save_handle_map	endp

; Restores the EMS map context saved for the supplied handle. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_restore_handle_map	proc	far
	push bp
	mov bp, sp
	mov ah, 48h
	mov dx, word ptr [bp+6]
	int 67h
	and ah, ah
	je L0120
	call far ptr _ems_fatal_error
L0120:
	pop bp
	retf
_ems_restore_handle_map	endp

; Maps the requested logical EMS pages from a caller-supplied descriptor list. The recorded static
; call path contains no S/R draw or SaveRec write.
_ems_map_multiple_pages	proc	far
	push bp
	mov bp, sp
	push si
	push ds
	mov dx, word ptr [bp+6]
	mov cx, word ptr [bp+8]
	mov ax, 5000h
	lds si, dword ptr [bp+0Ah]
	int 67h
	and ah, ah
	je L013E
	call far ptr _ems_fatal_error
L013E:
	xor al, al
	pop ds
	pop si
	pop bp
	retf
_ems_map_multiple_pages	endp

; Maps multiple EMS logical pages to segments using the supplied descriptor list. The recorded
; static call path contains no S/R draw or SaveRec write.
_ems_map_multiple_segments	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	mov dx, word ptr [bp+6]
	mov cx, word ptr [bp+8]
	lds si, dword ptr [bp+0Ah]
	mov ax, 5001h
	int 67h
	and ah, ah
	je L0160
	call far ptr _ems_fatal_error
L0160:
	xor al, al
	pop si
	pop ds
	pop bp
	retf
_ems_map_multiple_segments	endp

; Requests the EMS manager to copy the region described by the caller?s move descriptor. The
; recorded static call path contains no S/R draw or SaveRec write.
_ems_move_region	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	lds si, dword ptr [bp+6]
	mov ax, 5700h
	int 67h
	and ah, ah
	je L017C
	call far ptr _ems_fatal_error
L017C:
	xor al, al
	pop si
	pop ds
	pop bp
	retf
_ems_move_region	endp

; Changes an EMS allocation?s page count for the supplied handle. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_resize_handle	proc	far
	push bp
	mov bp, sp
	mov dx, word ptr [bp+6]
	mov bx, word ptr [bp+8]
	mov ah, 51h
	int 67h
	and ah, ah
	je L0198
	call far ptr _ems_fatal_error
L0198:
	xor al, al
	pop bp
	retf
_ems_resize_handle	endp

; Queries and stores the number of EMS pages that can be mapped simultaneously. The recorded
; static call path contains no S/R draw or SaveRec write.
_ems_query_mappable_count	proc	far
	mov ax, 5801h
	int 67h
	and ah, ah
	je L01AA
	call far ptr _ems_fatal_error
L01AA:
	mov ems_mappable, cx
	retf
_ems_query_mappable_count	endp

; Writes the list of currently mappable EMS pages into the caller?s buffer and stores its count.
; The recorded static call path contains no S/R draw or SaveRec write.
_ems_get_mappable_pages	proc	far
	push bp
	mov bp, sp
	push di
	les di, dword ptr [bp+6]
	mov ax, 5800h
	int 67h
	and ah, ah
	je L01C4
	call far ptr _ems_fatal_error
L01C4:
	mov ems_mappable, cx
	pop di
	pop bp
	retf
_ems_get_mappable_pages	endp

; Assigns the supplied name to an EMS handle using the EMS name function.
_ems_set_handle_name	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	mov dx, word ptr [bp+6]
	lds si, dword ptr [bp+8]
	mov ax, 5301h
	int 67h
	pop si
	pop ds
	pop bp
	retf
_ems_set_handle_name	endp

; Looks up an EMS allocation by its supplied name and returns the manager?s handle result. The
; recorded static call path contains no S/R draw or SaveRec write.
_ems_find_named_handle	proc	far
	push bp
	mov bp, sp
	push ds
	push si
	lds si, dword ptr [bp+6]
	mov ax, 5401h
	int 67h
	mov al, dl
	pop si
	pop ds
	pop bp
	retf
_ems_find_named_handle	endp

; Associates the supplied page-map buffer with an EMS alternate-map slot. The recorded static call
; path contains no S/R draw or SaveRec write.
_ems_set_alternate_map	proc	far
	push bp
	mov bp, sp
	push di
	mov ax, 5B01h
	mov bl, byte ptr [bp+6]
	les di, dword ptr [bp+8]
	int 67h
	xor al, al
	pop di
	pop bp
	retf
_ems_set_alternate_map	endp

; Returns the EMS alternate-map slot selected by the manager. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_get_alternate_map	proc	far
	push di
	mov ax, 5B00h
	int 67h
	mov al, bl
	pop di
	retf
_ems_get_alternate_map	endp

; Queries and stores the byte size of an EMS alternate-map buffer. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_query_alternate_map_size	proc	far
	mov ax, 5B02h
	int 67h
	mov ems_altmap, dx
	retf
_ems_query_alternate_map_size	endp

; Requests allocation of an EMS alternate-map slot and returns the slot result. The recorded
; static call path contains no S/R draw or SaveRec write.
_ems_allocate_alternate_map	proc	far
	mov ax, 5B03h
	int 67h
	mov al, bl
	retf
_ems_allocate_alternate_map	endp

; Releases the EMS alternate-map slot supplied by the caller. The recorded static call path
; contains no S/R draw or SaveRec write.
_ems_free_alternate_map	proc	far
	push bp
	mov bp, sp
	mov bl, byte ptr [bp+6]
	mov ax, 5B04h
	int 67h
	xor al, al
	pop bp
	retf
_ems_free_alternate_map	endp

emm_name	db	'EMMXXXX0', 0

; Opens the EMMXXXX0 device name, closes it, then checks EMS status; returns whether an EMS
; manager responds. The recorded static call path contains no S/R draw or SaveRec write.
_ems_detect_manager	proc	far
	push ds
	push cs
	pop ds
	assume	ds:EMS_TEXT
	lea dx, emm_name
	assume	ds:DGROUP
	mov ax, 3D00h
	int 21h
	pop ds
	jb L025D
	mov bx, ax
	mov ah, 3Eh
	int 21h
	call far ptr _ems_query_status
	test ah, 0FFh
	jne L025D
	mov ax, 1
	retf
L025D:
	xor ax, ax
	retf
_ems_detect_manager	endp

; Enables EMS only when it is not disabled by the command line and a compatible manager/version and page frame are found.
_ems_initialize	proc	far
	push si
	test ems_active, 0FFh
	jne L02B5
	mov es, __psp
	mov si, 80h
	xor ax, ax
	mov dl, byte ptr es:[si]
	inc si
	mov cx, 80h
	xor ax, ax
L027A:
	xor bx, bx
L027C:
	mov dl, byte ptr es:[si]
	inc si
	cmp dl, byte ptr ems_off_opt[bx]
	je L028A
	loop L027A
	jmp short L0294
L028A:
	inc bx
	cmp byte ptr ems_off_opt[bx], 0
	je L02B5
	loop L027C
L0294:
	call far ptr _ems_detect_manager
	test ax, 0FFh
	je L02B5
	call far ptr _ems_query_version
	and ah, ah
	jne L02B5
	cmp al, 32h
	jl L02B5
	call far ptr _ems_query_page_frame
	mov ems_active, 1
L02B5:
	pop si
	retf
_ems_initialize	endp

; Executes a breakpoint and transfers to Punt for a failed EMS operation. The recorded static call
; path contains no S/R draw or SaveRec write.
_ems_fatal_error	proc	far
	int	3
	push ds
	mov ax, offset DGROUP:ems_error
	push ax
	jmp far ptr _Punt
	retf				; unreachable
_ems_fatal_error	endp

EMS_TEXT	ends
	end
