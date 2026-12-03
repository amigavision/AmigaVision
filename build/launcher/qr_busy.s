; Read-only busy query and worker-owned redraw invalidation through existing IPC.
 org PATCH_BASE
 dc.l command-PATCH_BASE,worker-PATCH_BASE,force_redraw-PATCH_BASE
command:
 cmp.l #8,d5
 beq query_busy
 cmp.l #9,d5
 bne old_command
 lea force_redraw(pc),a0
 move.l #1,(a0)
 bra.w $3a2e
query_busy:
 move.l 8(a5),a0
 move.l 34(a0),d0
 move.l d7,a0
 move.l d0,28(a0)
 bra.w $3a2e
old_command:
 ifd OLD_COMMAND
 bra.w OLD_COMMAND
 else
 moveq #6,d0
 cmp.l d5,d0
 bra.w $3a10
 endif
worker:
 movem.l d0/a0,-(sp)
 lea force_redraw(pc),a0
 tst.l (a0)
 beq worker_ready
 clr.l (a0)
 move.l -76(a5),a0 ; previous filename belongs to the worker, not the interrupt
 move.l a0,d0
 beq worker_ready
 clr.w -2(a0)
 clr.b (a0)
worker_ready:
 movem.l (sp)+,d0/a0
 ifd OLD_WORKER
 bra.w OLD_WORKER
 else
 move.l -28(a5),d0
 bra.w $3e3c
 endif
force_redraw: dc.l 0
 cnop 0,4
 dc.b 'QRBUSY02'
 dc.l PATCH_BASE
