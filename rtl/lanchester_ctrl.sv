// Lanchester's square-law strength evaluator and two-squad tactical FSM.
//
//   P_A  = K_MARINE * n_a^2          (K_MARINE = 1)
//   P_B  = K_MARINE * n_b^2
//   P_AB = K_MARINE * (n_a + n_b)^2
//   P_E  = K_ROACH  * n_e * (sum of min(hp,145)) / 145   (K_ROACH = 4, about Roach/Marine dps*hp)
//          square-law strength = firepower (n_e) x hit points (sum of HP in Roach units); equal to
//          K_ROACH * n_e^2 when every Roach is at full health. Division-free: q = round(8*sumHP/145)
//          = (sumHP*113 + 1024) >> 11 (exact 8*n_e at full HP, since 145*113 = 8*2048 + 1),
//          then P_E = (n_e * q + 1) >> 1.
//   P_T  = engagement threshold: P_E (tuned), 2*P_E (SW3 cautious) or P_E/2 (SW4 reckless)
//
// Squad states (per squad A/B):
//   2'd0 = ATTACK   : fight using target_select output
//   2'd1 = REGROUP  : too weak alone, other squad alive and apart: join it. If both squads
//                     regroup and only one is within Roach range, that one walks back to the safe
//                     one, which holds at its own centroid; otherwise the smaller walks to the
//                     larger, which holds (equal sizes: A walks, B holds). A squad regrouping alone
//                     walks to the other squad's centroid. Exception (reserve): a squad out of Roach
//                     range whose partner is strong enough on its own (P_other >= its current
//                     threshold) does not join: it HOLDs.
//   2'd2 = FALLBACK : too weak even combined (or alone) and within Roach range (squad centroid
//                     within DANGER_D2 of the enemy centroid): retreat. The retreat point is
//                     FALLBACK_STEP further away on each axis, clamped to the arena. Once out of
//                     range the squad enters HOLD. If it is still in range and the
//                     clamped retreat point is within CORNER of it on both axes (nowhere further
//                     to go), it commits to a last-stand ATTACK; FB_TIMEOUT decisions in a row
//                     retreating in range are a backstop. If both squads fall back, the smaller follows the larger
//                     one's retreat (equal sizes: B leads) and the leader's checks apply to both. A last stand is released by a new wave (more enemies) or
//                     reinforcements (more friendlies in that squad).
//   2'd3 = HOLD     : too weak, but out of Roach range (the Roaches are leashed): hold position at
//                     the squad's centroid (the follower at the leader's) and wait for reinforcements;
//                     or held in reserve while the other squad wins alone (see REGROUP).
//                     Safe, so it resets the FB_TIMEOUT count. HOLD -> FALLBACK if the Roaches come
//                     within range again; HOLD -> ATTACK once P >= P_T + HYST_MARGIN.
//
// Sequential datapath (meets 50 MHz): eval -> 16 accumulate cycles -> multiply -> centroid ->
// distance -> FSM, `done` pulses 21 cycles after `eval`. Inputs must stay stable meanwhile
// (frame_rx does not accept a new frame until the reply has been sent).
import sc2fpga_pkg::*;
module lanchester_ctrl #(
  parameter int HYST_MARGIN   = 8,      // margin to re-enter ATTACK from REGROUP/FALLBACK
  parameter int REGROUP_DIST2 = 6400,   // (5.0 map units * 16)^2 in Q.4 units^2
  parameter int FALLBACK_STEP = 96,     // 6.0 map units in Q.4
  parameter int DANGER_D2     = 16384,  // (8.0 map units * 16)^2: closer to the Roach centroid = in range
  parameter int ARENA_XLO = 376, ARENA_XHI = 664,   // DefeatRoaches arena, 1 unit inside its edges
  parameter int ARENA_YLO = 344, ARENA_YHI = 536,   // (x 23.5..41.5, y 21.5..33.5 map units)
  parameter int CORNER        = 16,     // retreat point within 1 map unit on both axes = cornered
  parameter int FB_TIMEOUT    = 56      // backstop: decisions in range (8 game loops each, ~20 s) before a last stand
) (
  input  logic           clk,
  input  logic           rst,
  input  logic           eval,          // 1-cycle pulse when a new V2 snapshot is committed
  input  logic           regroup_en,    // SW1: 0 = force ATTACK, 1 = enable Lanchester FSM
  input  logic           cautious,      // SW3: threshold 2*P_E
  input  logic           reckless,      // SW4: threshold P_E/2 (cautious wins if both)
  input  logic [4:0]     n_f, n_e,
  input  logic [CW-1:0]  f_x [MAX_UNITS], f_y [MAX_UNITS],
  input  logic [CW-1:0]  e_x [MAX_UNITS], e_y [MAX_UNITS],
  input  logic [7:0]     e_hp [MAX_UNITS],
  input  logic [MAX_UNITS-1:0] f_squad, // 0 = Squad A, 1 = Squad B

  output logic [1:0]     state_a, state_b,
  output logic           last_a, last_b,     // squad is in a committed last-stand ATTACK
  output logic [11:0]    p_a, p_b, p_ab, p_e, p_t,
  output logic [CW-1:0]  rally_ax, rally_ay, // REGROUP: other squad's centroid, or own (holding); FALLBACK: retreat point
  output logic [CW-1:0]  rally_bx, rally_by,
  output logic           together,
  output logic           done                // 1-cycle pulse when outputs are updated
);
  function automatic logic [8:0] sq_lut(input logic [4:0] n);
    sq_lut = (n > 5'd16) ? 9'd256 : 9'(n) * 9'(n);   // constant-folded per n by synthesis
  endfunction

  // Fixed-point reciprocal: round(32768 / n) for division-free centroids
  function automatic logic [15:0] recip_lut(input logic [4:0] n);
    case (n)
      5'd1:  recip_lut = 16'd32768; 5'd2:  recip_lut = 16'd16384;
      5'd3:  recip_lut = 16'd10923; 5'd4:  recip_lut = 16'd8192;
      5'd5:  recip_lut = 16'd6554;  5'd6:  recip_lut = 16'd5461;
      5'd7:  recip_lut = 16'd4681;  5'd8:  recip_lut = 16'd4096;
      5'd9:  recip_lut = 16'd3641;  5'd10: recip_lut = 16'd3277;
      5'd11: recip_lut = 16'd2979;  5'd12: recip_lut = 16'd2731;
      5'd13: recip_lut = 16'd2521;  5'd14: recip_lut = 16'd2341;
      5'd15: recip_lut = 16'd2185;  5'd16: recip_lut = 16'd2048;
      default: recip_lut = 16'd0;
    endcase
  endfunction

  function automatic logic [CW-1:0] round_clamp(input logic [30:0] prod);
    logic [30:0] r;
    r = prod + 31'd16384;
    round_clamp = (r[30:15] > 16'd2047) ? 11'd2047 : r[25:15];
  endfunction

  // One FALLBACK_STEP further from the enemy centroid on this axis, but not past the arena edge;
  // a squad already beyond the edge stays where it is (never closer to the enemy).
  function automatic logic [CW-1:0] away(input logic [CW-1:0] self_c, input logic [CW-1:0] enemy_c,
                                         input logic [CW-1:0] lo, input logic [CW-1:0] hi);
    logic signed [12:0] v;
    if (self_c > enemy_c) begin
      v = $signed({2'b0, self_c}) + 13'(FALLBACK_STEP);
      away = (v > $signed({2'b0, hi})) ? ((self_c > hi) ? self_c : hi) : v[CW-1:0];
    end else if (self_c < enemy_c) begin
      v = $signed({2'b0, self_c}) - 13'(FALLBACK_STEP);
      away = (v < $signed({2'b0, lo})) ? ((self_c < lo) ? self_c : lo) : v[CW-1:0];
    end else
      away = self_c;
  endfunction

  function automatic logic near(input logic [CW-1:0] a, input logic [CW-1:0] b);
    near = ((a > b) ? (a - b) : (b - a)) < CW'(CORNER);
  endfunction

  // strength needed to stay in (P_T) or re-enter (P_T + HYST_MARGIN) ATTACK
  function automatic logic [12:0] need_of(input logic [1:0] cur, input logic [11:0] p_thr);
    need_of = (cur == SQ_ATTACK) ? {1'b0, p_thr} : {1'b0, p_thr} + 13'(HYST_MARGIN);
  endfunction

  function automatic logic [1:0] rule(
    input logic [1:0]  cur,
    input logic [4:0]  n_other,
    input logic        is_together,
    input logic [11:0] p_self, p_comb, p_thr,
    input logic        danger, other_solo
  );
    logic [11:0] p_use;
    p_use = is_together ? p_comb : p_self;
    if ({1'b0, p_use} >= need_of(cur, p_thr)) rule = SQ_ATTACK;
    else if (!is_together && n_other != 0)    rule = (other_solo && !danger) ? SQ_HOLD : SQ_REGROUP;
    else                                       rule = SQ_FALLBACK;
  endfunction

  // ---------------- sequencer ----------------
  typedef enum logic [2:0] {L_IDLE, L_ACC, L_MUL, L_CEN, L_DIST, L_FSM} lstate_t;
  lstate_t ls;
  logic [4:0]  k;
  logic        r_en, r_caut, r_reck;
  logic [4:0]  na, nb, ne;
  logic [14:0] sax, say, sbx, sby, sex, sey;
  logic [11:0] s_ehp;            // sum of min(hp, 145) over the Roaches, max 16*145 = 2320
  logic [7:0]  ehp_q;            // round(8 * s_ehp / 145), max 128
  logic [30:0] m_ax, m_ay, m_bx, m_by, m_ex, m_ey;
  logic [CW-1:0] cxa, cya, cxb, cyb, cxe, cye;
  logic [11:0] pa_r, pb_r, pab_r, pe_r, pt_r;
  logic [D2W-1:0] d2_ab, d2_ae, d2_be;

  // per-squad persistent state
  logic [5:0]  fb_cnt_a, fb_cnt_b;
  logic [4:0]  prev_na, prev_nb, prev_ne;

  // FALLBACK geometry (combinational, used in L_FSM)
  logic [CW-1:0] rpxa, rpya, rpxb, rpyb;
  logic          dang_a, dang_b, corner_a, corner_b;
  assign rpxa = away(cxa, cxe, CW'(ARENA_XLO), CW'(ARENA_XHI));
  assign rpya = away(cya, cye, CW'(ARENA_YLO), CW'(ARENA_YHI));
  assign rpxb = away(cxb, cxe, CW'(ARENA_XLO), CW'(ARENA_XHI));
  assign rpyb = away(cyb, cye, CW'(ARENA_YLO), CW'(ARENA_YHI));
  assign dang_a = d2_ae < D2W'(DANGER_D2);
  assign dang_b = d2_be < D2W'(DANGER_D2);
  assign corner_a = near(rpxa, cxa) && near(rpya, cya);
  assign corner_b = near(rpxb, cxb) && near(rpyb, cyb);

  logic [3:0] ki;
  assign ki = k[3:0];

  // FSM step for one squad (combinational, used in L_FSM)
  logic [1:0] ns_a, ns_b;
  logic       nl_a, nl_b;
  logic [5:0] nc_a, nc_b;
  logic       tog_c;
  assign tog_c = (na != 0) && (nb != 0) && (d2_ab <= D2W'(REGROUP_DIST2));
  // both regrouping: if only one is in Roach range it walks to the safe one, which holds;
  // otherwise the larger squad holds and the smaller walks to it (tie: B holds)
  logic       hold_a, hold_b;
  assign hold_a = (ns_a == SQ_REGROUP) && (ns_b == SQ_REGROUP) && ((dang_a != dang_b) ? dang_b : (na > nb));
  assign hold_b = (ns_a == SQ_REGROUP) && (ns_b == SQ_REGROUP) && ((dang_a != dang_b) ? dang_a : (nb >= na));
  // each squad strong enough on its own at its current threshold (the partner then holds in reserve)
  logic       solo_a, solo_b;
  assign solo_a = (na != 0) && ({1'b0, pa_r} >= need_of(state_a, pt_r));
  assign solo_b = (nb != 0) && ({1'b0, pb_r} >= need_of(state_b, pt_r));

  // Both falling back: the smaller squad follows the larger one's retreat (tie: B leads), so they
  // stay together; the leader's position decides retreat, hold and last stand for both.
  logic [1:0] bs_a, bs_b;        // state from the rule, before the FALLBACK checks
  logic       bl_a, bl_b;        // committed last stand carried over
  logic       fol_a, fol_b;      // this squad follows the other one's FALLBACK

  always_comb begin
    logic new_wave;
    new_wave = (ne > prev_ne);
    bl_a = 1'b0;
    if (!r_en || ne == 0 || na == 0) bs_a = SQ_ATTACK;
    else if (last_a && !new_wave && !(na > prev_na)) begin bs_a = SQ_ATTACK; bl_a = 1'b1; end
    else bs_a = rule(state_a, nb, tog_c, pa_r, pab_r, pt_r, dang_a, solo_b);
    bl_b = 1'b0;
    if (!r_en || ne == 0 || nb == 0) bs_b = SQ_ATTACK;
    else if (last_b && !new_wave && !(nb > prev_nb)) begin bs_b = SQ_ATTACK; bl_b = 1'b1; end
    else bs_b = rule(state_b, na, tog_c, pb_r, pab_r, pt_r, dang_b, solo_a);
    fol_a = (bs_a == SQ_FALLBACK) && (bs_b == SQ_FALLBACK) && (nb >= na);
    fol_b = (bs_a == SQ_FALLBACK) && (bs_b == SQ_FALLBACK) && (na > nb);
    // Squad A
    ns_a = bs_a; nl_a = bl_a; nc_a = 6'd0;
    if (bs_a == SQ_FALLBACK) begin
      if (fol_a ? (dang_b && (corner_b || fb_cnt_a >= 6'(FB_TIMEOUT - 1)))
                : (dang_a && (corner_a || fb_cnt_a >= 6'(FB_TIMEOUT - 1)))) begin
        ns_a = SQ_ATTACK; nl_a = 1'b1;
      end else if (fol_a ? dang_b : dang_a) nc_a = fb_cnt_a + 6'd1;
      else ns_a = SQ_HOLD;                       // out of range: safe to hold (count stays 0)
    end
    // Squad B
    ns_b = bs_b; nl_b = bl_b; nc_b = 6'd0;
    if (bs_b == SQ_FALLBACK) begin
      if (fol_b ? (dang_a && (corner_a || fb_cnt_b >= 6'(FB_TIMEOUT - 1)))
                : (dang_b && (corner_b || fb_cnt_b >= 6'(FB_TIMEOUT - 1)))) begin
        ns_b = SQ_ATTACK; nl_b = 1'b1;
      end else if (fol_b ? dang_a : dang_b) nc_b = fb_cnt_b + 6'd1;
      else ns_b = SQ_HOLD;
    end
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      ls <= L_IDLE; k <= 0; done <= 0;
      r_en <= 0; r_caut <= 0; r_reck <= 0;
      na <= 0; nb <= 0; ne <= 0;
      sax <= 0; say <= 0; sbx <= 0; sby <= 0; sex <= 0; sey <= 0; s_ehp <= 0; ehp_q <= 0;
      m_ax <= 0; m_ay <= 0; m_bx <= 0; m_by <= 0; m_ex <= 0; m_ey <= 0;
      cxa <= 0; cya <= 0; cxb <= 0; cyb <= 0; cxe <= 0; cye <= 0;
      pa_r <= 0; pb_r <= 0; pab_r <= 0; pe_r <= 0; pt_r <= 0; d2_ab <= 0; d2_ae <= 0; d2_be <= 0;
      state_a <= SQ_ATTACK; state_b <= SQ_ATTACK; last_a <= 0; last_b <= 0;
      fb_cnt_a <= 0; fb_cnt_b <= 0; prev_na <= 0; prev_nb <= 0; prev_ne <= 0;
      p_a <= 0; p_b <= 0; p_ab <= 0; p_e <= 0; p_t <= 0;
      rally_ax <= 0; rally_ay <= 0; rally_bx <= 0; rally_by <= 0; together <= 0;
    end else begin
      done <= 1'b0;
      case (ls)
        L_IDLE:
          if (eval) begin
            ls <= L_ACC; k <= 0;
            r_en <= regroup_en; r_caut <= cautious; r_reck <= reckless & ~cautious;
            na <= 0; nb <= 0; ne <= n_e;
            sax <= 0; say <= 0; sbx <= 0; sby <= 0; sex <= 0; sey <= 0; s_ehp <= 0;
          end
        L_ACC: begin
          if (k < n_f) begin
            if (!f_squad[ki]) begin
              na <= na + 5'd1; sax <= sax + 15'(f_x[ki]); say <= say + 15'(f_y[ki]);
            end else begin
              nb <= nb + 5'd1; sbx <= sbx + 15'(f_x[ki]); sby <= sby + 15'(f_y[ki]);
            end
          end
          if (k < n_e) begin
            sex <= sex + 15'(e_x[ki]); sey <= sey + 15'(e_y[ki]);
            s_ehp <= s_ehp + ((e_hp[ki] > 8'd145) ? 12'd145 : 12'(e_hp[ki]));
          end
          k <= k + 5'd1;
          if (ki == 4'd15) ls <= L_MUL;
        end
        L_MUL: begin
          m_ax <= 31'(sax) * 31'(recip_lut(na)); m_ay <= 31'(say) * 31'(recip_lut(na));
          m_bx <= 31'(sbx) * 31'(recip_lut(nb)); m_by <= 31'(sby) * 31'(recip_lut(nb));
          m_ex <= 31'(sex) * 31'(recip_lut(ne)); m_ey <= 31'(sey) * 31'(recip_lut(ne));
          pa_r  <= 12'(sq_lut(na));
          pb_r  <= 12'(sq_lut(nb));
          pab_r <= 12'(sq_lut(na + nb));
          ehp_q <= 8'((({7'b0, s_ehp} * 19'd113) + 19'd1024) >> 11);   // 8 * HP in Roach units
          ls <= L_CEN;
        end
        L_CEN: begin
          cxa <= round_clamp(m_ax); cya <= round_clamp(m_ay);
          cxb <= round_clamp(m_bx); cyb <= round_clamp(m_by);
          cxe <= round_clamp(m_ex); cye <= round_clamp(m_ey);
          pe_r <= 12'(((13'(ne) * 13'(ehp_q)) + 13'd1) >> 1);       // K_ROACH * n_e * HP/145
          ls <= L_DIST;
        end
        L_DIST: begin
          logic signed [11:0] dx, dy, ax, ay, bx, by;
          dx = $signed({1'b0, cxa}) - $signed({1'b0, cxb});
          dy = $signed({1'b0, cya}) - $signed({1'b0, cyb});
          ax = $signed({1'b0, cxa}) - $signed({1'b0, cxe});
          ay = $signed({1'b0, cya}) - $signed({1'b0, cye});
          bx = $signed({1'b0, cxb}) - $signed({1'b0, cxe});
          by = $signed({1'b0, cyb}) - $signed({1'b0, cye});
          d2_ab <= D2W'(dx * dx) + D2W'(dy * dy);
          d2_ae <= D2W'(ax * ax) + D2W'(ay * ay);
          d2_be <= D2W'(bx * bx) + D2W'(by * by);
          pt_r <= r_caut ? {pe_r[10:0], 1'b0} : r_reck ? {1'b0, pe_r[11:1]} : pe_r;
          ls <= L_FSM;
        end
        default: begin // L_FSM
          state_a <= ns_a; state_b <= ns_b;
          last_a <= nl_a; last_b <= nl_b;
          fb_cnt_a <= nc_a; fb_cnt_b <= nc_b;
          prev_na <= na; prev_nb <= nb; prev_ne <= ne;
          // FALLBACK: retreat point (in Roach range); HOLD: own centroid (out of range)
          if (ns_a == SQ_FALLBACK || ns_a == SQ_HOLD) begin
            rally_ax <= fol_a ? (dang_b ? rpxb : cxb) : (dang_a ? rpxa : cxa);
            rally_ay <= fol_a ? (dang_b ? rpyb : cyb) : (dang_a ? rpya : cya);
          end else begin
            rally_ax <= (nb != 0 && !hold_a) ? cxb : cxa;
            rally_ay <= (nb != 0 && !hold_a) ? cyb : cya;
          end
          if (ns_b == SQ_FALLBACK || ns_b == SQ_HOLD) begin
            rally_bx <= fol_b ? (dang_a ? rpxa : cxa) : (dang_b ? rpxb : cxb);
            rally_by <= fol_b ? (dang_a ? rpya : cya) : (dang_b ? rpyb : cyb);
          end else begin
            rally_bx <= (na != 0 && !hold_b) ? cxa : cxb;
            rally_by <= (na != 0 && !hold_b) ? cya : cyb;
          end
          p_a <= pa_r; p_b <= pb_r; p_ab <= pab_r; p_e <= pe_r; p_t <= pt_r;
          together <= tog_c;
          done <= 1'b1;
          ls <= L_IDLE;
        end
      endcase
    end
  end
endmodule
