; Provides ten far jump entries into the memory manager. The database reader calls these hook
; addresses instead of the underlying allocation functions.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 2CFB; complete original translation unit.
; Windows: none (DOS only), based on the platform-specific code or DOS release data.
; Build profile: masm510; /Mx.
;
; Ten far jumps into the memory manager (module 171C), placed after the
; runtime's EMULATOR_TEXT (2CFB:0000-0001).  The database modules 19A9/19DC
; call these entry points instead of the 171C functions.  Genuine assembly:
; a C function cannot consist of a bare "jmp far" (MSC always emits a
; prologue or at least retf after the body), and each entry is exactly the
; 5-byte EA instruction.
;
; Symbol evidence notes (descriptive unless marked recovered):
; mem_hook_ralloc: Converge duplicate primary code registrations at root:2CFB:0002.
; mem_hook_rallocfree: Converge duplicate primary code registrations at root:2CFB:0007.
; mem_hook_rallocsettype: Converge duplicate primary code registrations at root:2CFB:002F.

extrn   _Ralloc:far
                extrn   _RallocFree:far
                extrn   _RallocFreshen:far
                extrn   _mem_handle_age_delta:far
                extrn   _RallocSize:far
                extrn   _RallocFreed:far
                extrn   _RallocMemoryFree:far
                extrn   _RallocRealloc:far
                extrn   _RallocType:far
                extrn   _RallocSetType:far

MEMHOOK_TEXT    segment word public 'CODE'
                assume  cs:MEMHOOK_TEXT

                public  _mem_hook_ralloc
                public  _mem_hook_rallocfree
                public  _mem_hook_rallocfreshen
                public  _mem_hook_age_delta
                public  _mem_hook_rallocsize
                public  _mem_hook_rallocfreed
                public  _mem_hook_rallocmemoryfree
                public  _mem_hook_rallocrealloc
                public  _mem_hook_ralloctype
                public  _mem_hook_rallocsettype

; Far-jumps to Ralloc through the resource database allocator hook table. The recorded static call
; path contains no S/R draw or SaveRec write.
_mem_hook_ralloc:  jmp     _Ralloc
; Far-jumps to the allocator?s handle-release entry so resource modules can call it through their
; hook table. The recorded static call path contains no S/R draw or SaveRec write.
_mem_hook_rallocfree:  jmp     _RallocFree
; Far-jumps to RallocFreshen through the resource database allocator hook table. The recorded
; static call path contains no S/R draw or SaveRec write.
_mem_hook_rallocfreshen:  jmp     _RallocFreshen
; Far-jumps to the allocator block-age query through the resource database hook table. The
; recorded static call path contains no S/R draw or SaveRec write.
_mem_hook_age_delta:  jmp     _mem_handle_age_delta
; Far-jumps to RallocSize through the resource database allocator hook table. The recorded static
; call path contains no S/R draw or SaveRec write.
_mem_hook_rallocsize:  jmp     _RallocSize
; Far-jumps to RallocFreed through the resource database allocator hook table. The recorded static
; call path contains no S/R draw or SaveRec write.
_mem_hook_rallocfreed:  jmp     _RallocFreed
; Far-jumps to RallocMemoryFree through the resource database allocator hook table. The recorded
; static call path contains no S/R draw or SaveRec write.
_mem_hook_rallocmemoryfree:  jmp     _RallocMemoryFree
; Far-jumps to RallocRealloc through the resource database allocator hook table. The recorded
; static call path contains no S/R draw or SaveRec write.
_mem_hook_rallocrealloc:  jmp     _RallocRealloc
; Far-jumps to RallocType through the resource database hook table. The recorded static call path
; contains no S/R draw or SaveRec write.
_mem_hook_ralloctype:  jmp     _RallocType
; Far-jumps to the allocator?s block-class setter so resource modules can call it through their
; hook table. The recorded static call path contains no S/R draw or SaveRec write.
_mem_hook_rallocsettype:  jmp     _RallocSetType

MEMHOOK_TEXT    ends
                end
