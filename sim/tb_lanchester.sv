`timescale 1ns/1ps
import sc2fpga_pkg::*;

module tb_lanchester;
  logic clk = 0, rst = 1, eval = 0, regroup_en = 1, cautious = 0, reckless = 0;
  logic [4:0] n_f = 0, n_e = 0;
  logic [CW-1:0] f_x [MAX_UNITS], f_y [MAX_UNITS], e_x [MAX_UNITS], e_y [MAX_UNITS];
  logic [MAX_UNITS-1:0] f_squad = '0;
  logic [7:0] e_hp [MAX_UNITS];

  logic [1:0] state_a, state_b;
  logic [11:0] p_a, p_b, p_ab, p_e, p_t;
  logic last_a, last_b;
  logic [CW-1:0] rally_ax, rally_ay, rally_bx, rally_by;
  logic together, done;
  int ex = 900, ey = 400;   // Roach position used by step_eval
  int hp = 145;             // Roach health used by step_eval

  always #10 clk = ~clk;

  lanchester_ctrl dut (.*);

  task automatic step_eval(
    input int na, input int ax, input int ay,
    input int nb, input int bx, input int by,
    input int ne, input logic en
  );
    regroup_en = en;
    n_f = 5'(na + nb);
    n_e = 5'(ne);
    f_squad = '0;
    for (int k = 0; k < MAX_UNITS; k++) begin e_x[k] = CW'(ex); e_y[k] = CW'(ey); e_hp[k] = 8'(hp); end
    for (int k = 0; k < MAX_UNITS; k++) begin
      if (k < na) begin
        f_x[k] = CW'(ax); f_y[k] = CW'(ay); f_squad[k] = 1'b0;
      end else if (k < na + nb) begin
        f_x[k] = CW'(bx); f_y[k] = CW'(by); f_squad[k] = 1'b1;
      end else begin
        f_x[k] = '0; f_y[k] = '0;
      end
    end
    @(posedge clk); eval = 1;
    @(posedge clk); eval = 0;
    wait (done);
    @(posedge clk);
  endtask

  task automatic check(input string name, input logic cond);
    if (!cond) begin
      $display("FAIL [%s]: stA=%0d stB=%0d pA=%0d pB=%0d pAB=%0d pE=%0d tog=%0d rA=(%0d,%0d)",
               name, state_a, state_b, p_a, p_b, p_ab, p_e, together, rally_ax, rally_ay);
      $fatal(1);
    end else begin
      $display("PASS [%s]: stA=%0d stB=%0d pA=%0d pB=%0d pAB=%0d pE=%0d tog=%0d",
               name, state_a, state_b, p_a, p_b, p_ab, p_e, together);
    end
  endtask

  initial begin
    repeat (3) @(posedge clk);
    rst = 0;

    // 1) Two 5-Marine squads far apart (10 map units = 160 Q.4) vs 4 Roaches -> REGROUP (1).
    //    Equal sizes: A walks to B's centroid, B holds at its own.
    step_eval(5, 400, 400, 5, 560, 400, 4, 1);
    check("apart_weak_regroup", state_a == 1 && state_b == 1 && p_a == 25 && p_ab == 100 && p_e == 64 && !together && rally_ax == 560 && rally_bx == 560);

    // 2) They move within 2 map units (32 Q.4) -> combined 100 >= 64+8 -> ATTACK (0)
    step_eval(5, 464, 400, 5, 496, 400, 4, 1);
    check("together_reengage", state_a == 0 && state_b == 0 && together);

    // 3) Casualties drop them to 3+4=7 Marines (pAB=49 < 64) while together. The Roaches at x=900
    //    are 25+ map units away (out of range, leashed) -> HOLD (3): B (4, the leader) holds at its
    //    centroid and A (3) joins it.
    step_eval(3, 464, 400, 4, 496, 400, 4, 1);
    check("depleted_hold", state_a == 3 && state_b == 3 && p_ab == 49 && together &&
          rally_ax == 496 && rally_bx == 496 && rally_ay == 400 && rally_by == 400);

    // 4) Hysteresis check: 4+4=8 Marines (pAB=64 == pE=64, below 64+8=72) -> stays HOLD (3)
    step_eval(4, 464, 400, 4, 496, 400, 4, 1);
    check("hysteresis_no_flicker", state_a == 3 && state_b == 3);

    // 5) One Roach dies (ne=3 -> pE=36; 64 >= 36+8=44) -> re-enters ATTACK (0)
    step_eval(4, 464, 400, 4, 496, 400, 3, 1);
    check("enemy_weakened_attack", state_a == 0 && state_b == 0);

    // 6) SW1=0 disables regrouping even when weak and apart -> ATTACK (0)
    step_eval(5, 400, 400, 5, 560, 400, 4, 0);
    check("sw1_off_bypass", state_a == 0 && state_b == 0);

    // 7) SW3 cautious: 10 Marines (100) vs 4 Roaches needs 2*64 = 128 -> too weak; out of range: HOLD
    cautious = 1;
    step_eval(5, 464, 400, 5, 496, 400, 4, 1);
    check("cautious_hold", state_a == 3 && state_b == 3 && p_t == 128);

    // 8) SW4 reckless: 7 Marines (49) vs 4 Roaches needs 64/2 = 32 -> ATTACK
    cautious = 0; reckless = 1;
    step_eval(3, 464, 400, 4, 496, 400, 4, 1);
    check("reckless_attack", state_a == 0 && state_b == 0 && p_t == 32);

    // 9) Tuned, Roaches out of range: holding is safe, no last stand however long it lasts
    reckless = 0;
    for (int i = 0; i < 60; i++) step_eval(3, 464, 400, 4, 496, 400, 4, 1);
    check("hold_safe", state_a == 3 && state_b == 3 && !last_a && !last_b && rally_ax == 496 && rally_bx == 496);

    // 9b) Roaches 4 units away (in range) with room to retreat: HOLD -> FALLBACK (2), retreat point
    //     away from the Roaches. They stay in range: 56 decisions retreating -> backstop last stand
    ex = 560; ey = 400;
    step_eval(3, 464, 400, 4, 496, 400, 4, 1);
    check("hold_to_fallback", state_a == 2 && state_b == 2 && !last_a && rally_bx == 496 - 96);
    for (int i = 0; i < 55; i++) step_eval(3, 464, 400, 4, 496, 400, 4, 1);
    check("last_stand_backstop", state_a == 0 && state_b == 0 && last_a && last_b);

    // 10) Roaches 7 units to +x (in range). B (4) leads: retreat 96 to -x and to -y away from the
    //     Roaches, clamped to the arena edge y 344. A (3) follows B's retreat point.
    step_eval(3, 500, 450, 4, 500, 430, 0, 1);            // zero-enemy sync clears the last stand
    ex = 600; ey = 440;
    step_eval(3, 500, 450, 4, 500, 430, 4, 1);
    check("in_range_retreat", state_a == 2 && state_b == 2 && !last_a &&
          rally_bx == 500 - 96 && rally_by == 344 && rally_ax == rally_bx && rally_ay == rally_by);

    // 11) Against the -x / +y corner with the Roaches 4-6 units away: nowhere to go -> last stand
    step_eval(3, 380, 540, 4, 380, 540, 0, 1);
    ex = 440; ey = 440;
    step_eval(3, 380, 540, 4, 380, 540, 4, 1);
    check("cornered_last_stand", state_a == 0 && state_b == 0 && last_a && last_b);

    // 12) P_E from Roach health: K * n_e * sumHP/145 (4*n_e^2 at full health)
    ex = 900; ey = 400;
    step_eval(3, 464, 400, 2, 496, 400, 0, 1);            // sync: ATTACK, no last stand
    hp = 90;
    step_eval(3, 464, 400, 2, 496, 400, 3, 1);            // 3 Roaches at 90 HP: P_E 23 <= P_AB 25
    check("wounded_stay_attack", state_a == 0 && state_b == 0 && p_e == 23 && p_ab == 25);
    hp = 145;
    step_eval(3, 464, 400, 2, 496, 400, 3, 1);            // full health again: P_E 36 > 25, out of range
    check("healed_hold", state_a == 3 && state_b == 3 && p_e == 36);
    hp = 255;
    step_eval(4, 464, 400, 3, 496, 400, 3, 1);            // HP over 145 counts as 145: 49 >= 36 + 8
    check("hp_clamp_attack", state_a == 0 && state_b == 0 && p_e == 36);
    hp = 145;

    // 13) Reinforce: A (5) in range of 2 Roaches attacks alone (25 >= 16); B (3) is safe and apart,
    //     so it holds in reserve (HOLD at its own centroid) instead of joining.
    ex = 600; ey = 440;
    step_eval(5, 500, 440, 3, 300, 440, 0, 1);            // sync
    step_eval(5, 500, 440, 3, 300, 440, 2, 1);
    check("reserve_hold", state_a == 0 && state_b == 3 && rally_bx == 300);
    //     A third Roach (P_E 36): both too weak alone, both REGROUP. A is in range, B is not:
    //     A walks back to B (although A is larger), B holds.
    step_eval(5, 500, 440, 3, 300, 440, 3, 1);
    check("danger_walks_to_safe", state_a == 1 && state_b == 1 && rally_ax == 300 && rally_bx == 300);
    //     Together: P_AB 64 >= 36 + 8, both attack.
    step_eval(5, 340, 440, 3, 300, 440, 3, 1);
    check("reinforced_attack", state_a == 0 && state_b == 0 && together);

    $display("ALL LANCHESTER TESTS PASSED");
    $finish;
  end
endmodule
