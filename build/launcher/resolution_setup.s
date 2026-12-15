; Five-choice Intuition requester. Keyboard/controller directions select four
; output groups; Space/Return/controller button selects 1080p/4K. Mouse works too.
start:
 movem.l d2-d7/a2-a6,-(sp)
 suba.l a4,a4
 suba.l a5,a5
 suba.l a2,a2
 move.l 4.w,a6
 lea dos_name(pc),a1
 moveq #0,d0
 jsr -552(a6)
 move.l d0,a4
 tst.l d0
 beq finish
 lea intuition_name(pc),a1
 moveq #36,d0
 jsr -552(a6)
 move.l d0,a5
 tst.l d0
 beq finish
 lea lowlevel_name(pc),a1
 moveq #37,d0
 jsr -552(a6)
 move.l d0,a2
 move.l a5,a6
 suba.l a0,a0
 lea easy(pc),a1
 suba.l a3,a3
 moveq #0,d0
 jsr -594(a6)
 move.l d0,d7
 cmp.l #1,d0
 bls finish
 ; Center on the requester's actual OS screen, rather than Intuition's
 ; default mouse-relative position. Keep the Workbench palette and mode.
 move.l d7,a0
 move.l 46(a0),a1 ; Window.WScreen
 moveq #0,d0
 move.w 12(a1),d0 ; Screen.Width
 moveq #0,d2
 move.w 8(a0),d2 ; Window.Width
 sub.l d2,d0
 asr.l #1,d0
 move.w 4(a0),d2 ; Window.LeftEdge
 ext.l d2
 sub.l d2,d0
 moveq #0,d1
 move.w 14(a1),d1 ; Screen.Height
 moveq #0,d2
 move.w 10(a0),d2 ; Window.Height
 sub.l d2,d1
 asr.l #1,d1
 move.w 6(a0),d2 ; Window.TopEdge
 ext.l d2
 sub.l d2,d1
 jsr -168(a6) ; MoveWindow, relative deltas as in the visibility dialog
 move.l #750,a3 ; 750 * Delay(2) = 30 seconds
 moveq #0,d4 ; controller armed only after neutral/released input
 moveq #0,d6 ; keyboard armed only after release
 moveq #-1,d2 ; candidate
 moveq #0,d3 ; candidate samples
poll:
 move.l a5,a6
 move.l d7,a0
 suba.l a1,a1
 moveq #0,d0
 jsr -600(a6)
 tst.l d0
 bmi poll_controls
 cmp.l #4,d0
 bls choose ; 1..4 are the first gadgets, 0 is the final Other gadget
poll_controls:
 move.l a2,d0
 beq pause
 move.l a2,a6
 moveq #1,d0
 jsr -30(a6)
 bsr controller_choice
 move.l d0,d5
 jsr -48(a6)
 and.l #$ffff,d0
 cmp.l #$4f,d0
 beq keyboard_left
 cmp.l #$4e,d0
 beq keyboard_right
 cmp.l #$4c,d0
 beq keyboard_up
 cmp.l #$4d,d0
 beq keyboard_down
 cmp.l #$40,d0
 beq keyboard_default
 cmp.l #$44,d0
 beq keyboard_default
 cmp.l #$43,d0
 beq keyboard_default
 moveq #1,d6
 bra check_controller
keyboard_left:
 moveq #2,d0
 bra keyboard_choose
keyboard_right:
 moveq #0,d0
 bra keyboard_choose
keyboard_up:
 moveq #3,d0
 bra keyboard_choose
keyboard_down:
 moveq #4,d0
 bra keyboard_choose
keyboard_default:
 moveq #1,d0
keyboard_choose:
 tst.l d6
 bne choose
check_controller:
 cmp.l #-1,d5
 bne check_candidate
 moveq #1,d4
 moveq #-1,d2
 moveq #0,d3
 bra pause
check_candidate:
 tst.l d4
 beq pause
 tst.l d5
 bmi reset_candidate ; diagonal directions or buttons+direction
 cmp.l d2,d5
 beq stable_candidate
 move.l d5,d2
 moveq #1,d3
 bra pause
stable_candidate:
 addq.l #1,d3
 cmp.l #3,d3
 blo pause
 move.l d5,d0
 bra choose
reset_candidate:
 moveq #-1,d2
 moveq #0,d3
pause:
 move.l a4,a6
 moveq #2,d1
 jsr -198(a6)
 subq.l #1,a3
 move.l a3,d0
 bne poll
 moveq #1,d0 ; timeout selects 1080p/4K through the normal save path
choose:
 move.l d0,d6
 move.l a5,a6
 move.l d7,a0
 jsr -372(a6)
 lea answers(pc),a0
 lsl.l #2,d6
 move.l (a0,d6.l),a0
 move.l a0,d2
 moveq #0,d3
answer_length:
 tst.b (a0)+
 beq write_answer
 addq.l #1,d3
 bra answer_length
write_answer:
 move.l a4,a6
 jsr -60(a6)
 move.l d0,d1
 jsr -48(a6)
finish:
 move.l 4.w,a6
 move.l a2,d0
 beq close_intuition
 move.l a2,a1
 jsr -414(a6)
close_intuition:
 move.l a5,d0
 beq close_dos
 move.l a5,a1
 jsr -414(a6)
close_dos:
 move.l a4,d0
 beq done
 move.l a4,a1
 jsr -414(a6)
done:
 movem.l (sp)+,d2-d7/a2-a6
 moveq #0,d0
 rts
controller_choice:
 move.l d0,d1
 and.l #$f0000000,d1
 cmp.l #$10000000,d1
 beq controller_bits
 cmp.l #$30000000,d1
 bne controller_neutral ; exclude mouse coordinates
controller_bits:
 move.l d0,d1
 and.l #$00fe0000,d1
 and.l #15,d0
 tst.l d1
 beq directions
 tst.l d0
 bne controller_invalid
 moveq #1,d0 ; any controller button -> 1080p/4K
 rts
directions:
 tst.l d0
 beq controller_neutral
 cmp.l #2,d0
 beq direction_left
 cmp.l #1,d0
 beq direction_right
 cmp.l #8,d0
 beq direction_up
 cmp.l #4,d0
 beq direction_down
controller_invalid:
 moveq #-2,d0
 rts
controller_neutral:
 moveq #-1,d0
 rts
direction_left:
 moveq #2,d0
 rts
direction_right:
 moveq #0,d0
 rts
direction_up:
 moveq #3,d0
 rts
direction_down:
 moveq #4,d0
 rts

easy: dc.l 20,0,title,body,gadgets
title: dc.b 'One-Time Resolution Setup',0
body:
 dc.b 'Choose your output resolution',10,10
 dc.b 'Button, space or return: 1080p/4K',10
 dc.b 'Up: 1440p                Down: 1600p',10
 dc.b 'Left: 1200p/1280p        Right: Other',10,10
 dc.b 'Use your controller, keyboard or mouse.',10,10
 dc.b "If you don't know what to select here, pick 1080p.",10
 dc.b '1080p is selected automatically after 30 seconds.',0
gadgets: dc.b '1080p or 4K|1200p or 1280p|1440p|1600p|Other',0
dos_name: dc.b 'dos.library',0
intuition_name: dc.b 'intuition.library',0
lowlevel_name: dc.b 'lowlevel.library',0
answer_other: dc.b 'other',10,0
answer_1080: dc.b '1080',10,0
answer_1200: dc.b '1200',10,0
answer_1440: dc.b '1440',10,0
answer_1600: dc.b '1600',10,0
 even
answers: dc.l answer_other,answer_1080,answer_1200,answer_1440,answer_1600
