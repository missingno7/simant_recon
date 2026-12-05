; Copies large blocks while stepping through segment paragraphs. The same assembly file also
; probes Tandy video memory and computes a checksum using 386 instructions.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 194D; complete original translation unit.
; Windows: none (DOS only), based on the platform-specific code or DOS release data.
; Build profile: masm510; /Mx.
;
; Root code frame 194D, linear 194D6-19591.
; Genuine assembly: 'and ax,ax'/'and dx,dx' tests (MSC emits or r,r), rep movsw with manual
; segment stepping, rep stosw/repe scasw video probe, 386 instructions (xor edx,edx; lodsd;
; shr edx,16) and push ds; push di; push si saves (MSC saves DI first, rule ASM-2).

_DATA	segment word public 'DATA'
	extrn	_mem_conventional_paragraphs:byte
	extrn	_mem_arena_start_segment:byte
_DATA	ends
DGROUP	group	_DATA

	extrn	_gfx_probe_display_adapters:far
	extrn	_gfx_bios_has_tandy_signature:far

HUGE_TEXT	segment word public 'CODE'
	assume	cs:HUGE_TEXT, ds:DGROUP

	public	_mem_copy_paragraphs
	public	_gfx_probe_tandy_video_area
	public	_mem_block_dword_checksum

; Copies the requested number of 16-byte paragraphs from source to destination; it is the
; allocator?s block-move primitive. The recorded static call path contains no S/R draw or SaveRec
; write.
_mem_copy_paragraphs	proc	far
	push bp
	mov bp, sp
	push ds
	push di
	push si
	les di, dword ptr [bp+6]
	lds si, dword ptr [bp+0Ah]
	mov dx, word ptr [bp+0Eh]
L0015:
	mov cx, 1000h
	cmp dx, cx
	jg L001E
	mov cx, dx
L001E:
	mov ax, cx
	shl cx, 1
	shl cx, 1
	shl cx, 1
	sub dx, ax
	rep movsw
	mov bx, es
	add bx, ax
	mov es, bx
	mov bx, ds
	add bx, ax
	mov ds, bx
	and dx, dx
	jne L0015
	pop si
	pop di
	pop ds
	pop bp
	retf
_mem_copy_paragraphs	endp

; Checks a candidate Tandy video-memory region by writing and reading an AA55h pattern after
; selecting BIOS mode 9; returns whether it survived. The recorded static call path contains no
; S/R draw or SaveRec write.
_gfx_probe_tandy_video_area	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push di
	call far ptr _gfx_probe_display_adapters
	cmp al, 2
	jne L0088
	call far ptr _gfx_bios_has_tandy_signature
	and ax, ax
	je L0088
	mov ax, word ptr _mem_arena_start_segment
	add ax, word ptr _mem_conventional_paragraphs
	sub ax, 400h
	mov word ptr [bp-2], ax
	mov es, ax
	xor di, di
	mov ax, 0AA55h
	mov cx, 800h
	rep stosw
	mov ax, 9
	int 10h
	mov es, word ptr [bp-2]
	xor di, di
	mov ax, 0AA55h
	mov cx, 800h
	repe scasw
	mov ax, 1
	jne L008A
L0088:
	xor ax, ax
L008A:
	pop di
	mov sp, bp
	pop bp
	retf
_gfx_probe_tandy_video_area	endp

; 386 code inside the 16-bit segment (the segment was opened before .386, so it stays USE16)
	.386
; Sums the dwords in a far memory block and folds the 32-bit accumulator to a 16-bit return value.
; The recorded static call path contains no S/R draw or SaveRec write.
_mem_block_dword_checksum	proc	far
	push bp
	mov bp, sp
	push si
	push ds
	lds si, dword ptr [bp+6]
	mov ax, ds
	sub ax, 3
	mov ds, ax
	mov cx, word ptr [si+2]
	add ax, 3
	mov ds, ax
	shr cx, 2
	xor edx, edx
	xor ah, ah
L00AE:
	lodsd
	add edx, eax
	loop L00AE
	mov ax, dx
	shr edx, 10h
	add ax, dx
	pop ds
	pop si
	pop bp
	retf
_mem_block_dword_checksum	endp

HUGE_TEXT	ends
	end
