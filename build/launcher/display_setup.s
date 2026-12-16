; Controller-aware asynchronous EasyRequest. Outputs 31 or 15 to stdout.
; Build: vasm -m68000 -Fhunkexe -o avs-display-setup display_setup.s
start:
 movem.l d2-d7/a2-a6,-(sp)
 suba.l a4,a4
 suba.l a5,a5
 suba.l a2,a2
 moveq #-1,d6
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
 move.l d0,a2 ; optional: mouse/standard requester keys remain usable
 move.l a5,a6
 suba.l a0,a0
 lea easy(pc),a1
 suba.l a3,a3
 moveq #0,d0
 jsr -594(a6)
 move.l d0,d7
 cmp.l #1,d0
 bls finish ; failed creation: no choice is emitted or saved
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
 jsr -168(a6) ; MoveWindow
 moveq #0,d4 ; require neutral controls before accepting a direction
 moveq #0,d2 ; last direction
 moveq #0,d3 ; consecutive samples
 moveq #0,d6 ; keyboard armed after observing arrows released
poll:
 move.l a5,a6
 move.l d7,a0
 suba.l a1,a1
 moveq #0,d0
 jsr -600(a6) ; SysReqHandler, nonblocking
 cmp.l #1,d0
 beq choose_31
 tst.l d0
 beq choose_15
 move.l a2,d0
 beq pause
 move.l a2,a6
 moveq #1,d0
 jsr -30(a6) ; ReadJoyPort(1)
 bsr directions
 move.l d0,d5
 ; Port 0 is the mouse port: auto-detection can transiently report joystick
 ; directions there. Use port 1, matching the launcher itself.
 jsr -48(a6) ; GetKey; raw left/right, ignore qualifiers and key-up
 and.l #$ffff,d0
 cmp.l #$4f,d0
 beq keyboard_left
 cmp.l #$4e,d0
 beq keyboard_right
 moveq #1,d6 ; keyboard release is independent of joystick state
 bra check_neutral
keyboard_left:
 tst.l d6
 bne choose_31 ; explicit keyboard input takes priority over joystick noise
 bra check_neutral
keyboard_right:
 tst.l d6
 bne choose_15
check_neutral:
 tst.l d5
 bne check_choice
 moveq #1,d4
 moveq #0,d2
 moveq #0,d3
 bra pause
check_choice:
 tst.l d4
 beq pause
 cmp.l #3,d5 ; simultaneous/opposing directions reset the candidate
 beq reset_direction
 cmp.l d2,d5
 beq stable_direction
 move.l d5,d2
 moveq #1,d3
 bra pause
stable_direction:
 addq.l #1,d3
 cmp.l #3,d3 ; filter single-poll detection noise (about 0.1 seconds)
 blo pause
 cmp.l #2,d5
 beq choose_31
 cmp.l #1,d5
 beq choose_15
reset_direction:
 moveq #0,d2
 moveq #0,d3
pause:
 move.l a4,a6
 moveq #2,d1
 jsr -198(a6) ; Delay, avoid spinning while the requester is open
 bra poll
choose_15:
 moveq #15,d6
 bra close_request
choose_31:
 moveq #31,d6
close_request:
 move.l a5,a6
 move.l d7,a0
 jsr -372(a6)
 cmp.l #31,d6
 beq output_31
 lea answer_15(pc),a0
 bra write_answer
output_31:
 lea answer_31(pc),a0
write_answer:
 move.l a0,d2
 move.l a4,a6
 jsr -60(a6) ; Output, inherited stdout can be captured by Execute
 move.l d0,d1
 moveq #3,d3
 jsr -48(a6) ; Write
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
; ReadJoyPort can describe mouse coordinates in its low bits. Only joysticks
; and game controllers have direction bits that are meaningful here.
directions:
 move.l d0,d1
 and.l #$f0000000,d1
 cmp.l #$10000000,d1
 beq direction_bits
 cmp.l #$30000000,d1
 beq direction_bits
 moveq #0,d0
 rts
direction_bits:
 and.l #3,d0
 rts

easy:
 dc.l 20,0,title,body,gadgets
title: dc.b 'One-Time AmigaVision Display Setup',0
body:
 dc.b 'Are you using an emulator? Or an HDMI scaler / 15kHz CRT?',10,10
 dc.b '"Digital" will reduce interlacing artifacts in the',10
 dc.b 'launcher. This also works with original Commodore',10
 dc.b '1940/1942 bi-sync monitors.',10,10
 dc.b 'Use left/right on your controller, keyboard arrows',10
 dc.b 'or mouse to select.',10,10
 dc.b "If you don't know what any of this means, pick Digital.",0
gadgets: dc.b 'Digital: Emulator/HDMI/MiSTer|Analog: Scaler/15kHz/MiSTer',0
dos_name: dc.b 'dos.library',0
intuition_name: dc.b 'intuition.library',0
lowlevel_name: dc.b 'lowlevel.library',0
answer_15: dc.b '15',10
answer_31: dc.b '31',10
 even
