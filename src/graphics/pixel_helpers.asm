; Searches bytes, expands packed two bit pixels and inverts bytes. It also contains a breakpoint
; stub.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 24FA; complete original translation unit.
; Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Root code frame 24FA, linear 24FA4-25056.
; Genuine assembly: std/repne scasb/cld, a 4-byte xlat table in the code segment read with cs:,
; frameless-epilogue procs (pop bp without mov sp,bp) and push si; push di saves (rule ASM-2).

_DATA	segment word public 'DATA'
_DATA	ends
DGROUP	group	_DATA

BITS_TEXT	segment word public 'CODE'
	assume	cs:BITS_TEXT, ds:DGROUP

	public	_MemRChr
	public	_ConvertMonoToTandy
	public	_invert
	public	_debug_breakpoint

; Searches a byte range backward for the requested value and returns the far address of the last
; match, or null. The recorded static call path contains no S/R draw or SaveRec write.
_MemRChr	proc	far
	push bp
	mov bp, sp
	push di
	std
	les di, dword ptr [bp+6]
	mov al, byte ptr [bp+0Ah]
	mov cx, word ptr [bp+0Ch]
	repne scasb
	cld
	jne L001E
	mov dx, es
	mov ax, di
	inc ax
	jmp short L0022
L001E:
	xor dx, dx
	xor ax, ax
L0022:
	pop di
	pop bp
	retf
_MemRChr	endp

; 2-bit pixel -> 8 pixels of the byte (0, 1, 2, 3 -> FFh, F0h, 0Fh, 0)
ExpandTable	db	0FFh, 0F0h, 0Fh, 0

; Expands packed two-bit pixels into the byte pattern used by the Tandy display buffer; it writes
; only the supplied bitmap. The recorded static call path contains no S/R draw or SaveRec write.
_ConvertMonoToTandy	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	les di, dword ptr [bp+6]
	lds si, dword ptr [bp+0Ah]
	mov dx, word ptr [bp+0Eh]
	inc dx
	shr dx, 1
L003B:
	mov cx, dx
L003D:
	mov ah, byte ptr [si]
	inc si
	mov bh, ah
	xor bl, bl
	rol bx, 1
	rol bx, 1
	mov ah, bh
	xor bh, bh
	mov al, byte ptr cs:[bx+ExpandTable]
	stosb
	dec cx
	je L0096
	mov bh, ah
	xor bl, bl
	rol bx, 1
	rol bx, 1
	mov ah, bh
	xor bh, bh
	mov al, byte ptr cs:[bx+ExpandTable]
	stosb
	dec cx
	je L0096
	mov bh, ah
	xor bl, bl
	rol bx, 1
	rol bx, 1
	mov ah, bh
	xor bh, bh
	mov al, byte ptr cs:[bx+ExpandTable]
	stosb
	dec cx
	je L0096
	mov bh, ah
	xor bl, bl
	rol bx, 1
	rol bx, 1
	mov ah, bh
	xor bh, bh
	mov al, byte ptr cs:[bx+ExpandTable]
	stosb
	dec cx
	je L0096
	jmp L003D
L0096:
	dec word ptr [bp+10h]
	jne L003B
	pop ds
	pop di
	pop si
	pop bp
	retf
_ConvertMonoToTandy	endp

; Bitwise-complements the requested number of bytes at the supplied far pointer. The recorded
; static call path contains no S/R draw or SaveRec write.
_invert	proc	far
	push bp
	mov bp, sp
	push di
	mov cx, word ptr [bp+0Ah]
	les di, dword ptr [bp+6]
L00AA:
	mov al, byte ptr es:[di]
	not al
	stosb
	loop L00AA
	pop di
	pop bp
	retf
_invert	endp

; Executes the DOS INT 3 breakpoint instruction; it has no normal game-state update. The recorded
; static call path contains no S/R draw or SaveRec write.
_debug_breakpoint	proc	far
	int 3
_debug_breakpoint	endp

BITS_TEXT	ends
	end
