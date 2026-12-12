# Báo cáo cá nhân · Day26 Release gate — NguyenVanMinh-2A202603771

> Mọi số liệu dưới đây lấy từ report JSON trong `submission/reports/`, log trong `submission/evidence/`, `release/registry.json` và `release/audit_log.jsonl` của chính em (MSSV `2A202603771`, dataset `ds-ebdb8f16b1`). Không có key hay dữ liệu cá nhân thật trong báo cáo.

## 1. Thông tin

- Họ tên: Nguyễn Văn Minh
- MSSV (trùng `student.yaml`): 2A202603771
- Email: 138495394+vminh21@users.noreply.github.com (GitHub `vminh21`)
- Link repository: https://github.com/vminh21/K5-Track2-DAY26-NguyenVanMinh-2A202603771-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-ebdb8f16b1` (20 ticket, 9 ticket cần `lookup_order`); dữ liệu cao điểm: `ds-9990a08099`
- Hệ điều hành / Python: macOS (Darwin 25.6.0) / Python 3.12.16 (venv); google-adk 2.16.1, langfuse 4.18.0
- Langfuse: project ở vùng US (`https://us.cloud.langfuse.com`)

## 2. CP1 — Trace agent ADK

Lần chạy thành công: `submission/evidence/cp1-run.txt` (12/12/2026 ~15:29 UTC, model `gemini-3.5-flash-lite`, xem mục 8 về lỗi 429). Thuộc tính trace và score đã được kiểm qua Langfuse API: `submission/evidence/cp1-verify-langfuse.txt`.

| Example | Trace id | Điều cần thấy trên Langfuse | Ảnh |
|---|---|---|---|
| 1 — tool call | `e765bbf1d7b331dc0422e3e85b6c6bdb` | `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` + span tool `say_hello` | `submission/evidence/cp1-trace-example1.jpg` |
| 2 — named trace | `12a7dbdc4c3a9ab1f3b1528adbde6c4f` | tên `hello-agent-request`, tag `google-adk`, `cookbook`, metadata `example = named-trace` | `submission/evidence/cp1-trace-named-1.jpg`, `cp1-trace-named-2.jpg` |
| 3 — pipeline | `adefd61c991ab53138cb1d3c9bda395c` | `invoke_workflow research_pipeline` với span riêng `agent_run [researcher]`, `agent_run [writer]`, token từng `call_llm` | `submission/evidence/cp1-trace-pipeline.jpg` |
| 4 — score | `75c74d34685d16a2f24eb216ef5568bb` | span `adk-request` + score `user-feedback = 1` (NUMERIC, "The answer was helpful.") | `submission/evidence/cp1-trace-score.jpg` |

Kết quả: agent luôn gọi `say_hello` và trả lời "Hello Langfuse 👋". `writer` tóm tắt đúng 2 ý `researcher` tìm được về Langfuse (open-source LLM engineering platform; prompt management, cost tracking, latency, feedback trong một dashboard). Hai ý này truyền qua `session.state["research_result"]` (`output_key="research_result"`, instruction của writer chứa `{research_result}`). Pipeline nối bằng `Workflow(edges=[("START", researcher, writer)])`. Em đã kiểm tra graph sinh ra 2 cạnh `__START__ → researcher → writer`.

**Vì sao Example 2 phải dùng `run_async()`** (bằng chứng: `submission/evidence/cp1-verify-langfuse.txt`):

- **Cơ chế.** `propagate_attributes(...)` không gắn tên/tag/metadata vào một trace có sẵn. Nó đặt các giá trị đó vào **OpenTelemetry context** (lưu trong `contextvars`) của luồng thực thi hiện tại. Span nào được tạo ra *trong* context đó (`invocation`, `agent_run`, `call_llm`, tool) mới được ghi `langfuse.trace.name`, `langfuse.trace.tags`, metadata. `contextvars` gắn với thread/task. Một thread mới mặc định bắt đầu với **context rỗng**.
- **`run()` vs `run_async()`.** `runner.run()` là wrapper đồng bộ: nó tạo **thread nền** và chạy `asyncio.run(self.run_async(...))` trong thread đó. Trong bản cookbook gốc (ADK cũ), thread này không mang context của caller, nên span ADK rơi ra ngoài khối `with propagate_attributes(...)`. Kết quả là trace mất tên/tag/metadata, đó là lý do đề yêu cầu `run_async()`. `run_async()` chạy **ngay trong event loop và task của caller**. Span con thừa kế trực tiếp context của khối `with`, không phụ thuộc vào cách wrapper truyền context.
- **Bằng chứng trên trace của em:**
  - Example 2 `12a7dbdc4c3a9ab1f3b1528adbde6c4f` (`run_async` trong `propagate_attributes`) có `trace.name='hello-agent-request'`, `tags=['google-adk','cookbook']`, `metadata.example='named-trace'`.
  - Example 1 `e765bbf1d7b331dc0422e3e85b6c6bdb` (không bọc) không có tên/tag/metadata, root chỉ là `invocation [hello_app]`.
- **Điều em kiểm chứng thêm.** Với **google-adk 2.16.1** đang cài, mã nguồn `Runner.run()` đã sửa vấn đề này. Nó tạo thread bằng `contextvars.copy_context().run`, kèm comment *"A new thread starts with empty contextvars. Run it in a copy of the caller's so the invocation joins the caller's OpenTelemetry trace"*. Em chạy thử `scratch/cp1_sync_run_check.py`, bọc `runner.run()` (sync) trong `propagate_attributes(trace_name="sync-run-test", …)`. Trace `958ae7c10215f71d7723debe6bae83ea` **vẫn có** `trace.name='sync-run-test'` và tags/metadata. Vậy ở bản 2.16.1, `run()` không còn làm mất attribute. Lý do của đề đúng với bản ADK cũ, hoặc với bất kỳ wrapper nào sinh thread mà không copy context.
- **Vì sao vẫn nên dùng `run_async()`:** docstring của `run()` ghi rõ *"only for local testing… Consider using `run_async` for production"*. `run_async` không phụ thuộc vào việc wrapper có copy context hay không. Nó không tạo thread và event loop thứ hai, và chạy được bên trong chương trình async, ví dụ `main()` của file này đang ở trong `asyncio.run`. Nó cũng giữ được context cho Example 4, nơi span `adk-request` (`trace_context={"trace_id": predefined_trace_id}`) phải là cha của các span ADK để `create_score(trace_id=predefined_trace_id)` gắn vào đúng trace `75c74d34…`. Em đã kiểm qua API: `GET /api/public/v3/scores` trả về `user-feedback = 1 (NUMERIC)`.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`release/registry.json`, version 1, mirror sang Langfuse Prompt Management `logix-ops-triage` version 1, nhãn `production`). Log: `submission/evidence/cp2-init-eval.txt`.
- **Trường nào nằm trong digest, trường nào không, vì sao:** digest = SHA-256 của JSON chuẩn hóa (sort_keys đệ quy, separators cố định) chỉ gồm `model`, `params`, `prompt`, `tools`, lấy 16 ký tự hex đầu. Đây là các trường **quyết định hành vi** của trợ lý: đổi bất kỳ trường nào (temperature 0.2→0.3, tên tham số tool, một dòng prompt) thì output đổi, nên phải là một release unit khác. Các trường `name`, `description`, `commit_message` chỉ **mô tả**: sửa chính tả mô tả không được tạo version mới, nếu không digest mất ý nghĩa "cùng digest = cùng hành vi". Thứ tự key không ảnh hưởng digest (test `{"model","params":{temperature,max_tokens}}` đảo thứ tự cho cùng digest).
- **Metric baseline v1** (`submission/reports/eval-v1-417e8368.json`, run `eval-main-6ce21a0f`, version trên Langfuse `v1-417e8368`):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---|---|---|---|---|---|---|---|
| 63.3% | 85.0% | **40.0%** | 65.0% | 95.0% | 0.0% | 1073.6 ms | $0.000064 |

- **Field yếu nhất: `priority` (40%, sai 12/20 ticket).** Prompt v1 chỉ ghi "priority là P1, P2 hoặc P3" mà không có luật phân mức nào, nên model đoán mức ưu tiên. Lọc Langfuse theo version `v1-417e8368` (ảnh `submission/evidence/cp2-langfuse-filter-v1.jpg`; trace T007/T012: `cp2-trace-v1-T007.jpg`, `cp2-trace-v1-T012.jpg`), 3 trace minh họa:
  - `a01940575a57c1f0aca9385e69f461cd`, ticket **T007** (hàng hỏng): gold `P1, escalate=true`; output `"priority": "P2"`. Ca P1 bị hạ mức.
  - `202de0cc877bcf89529dcadc6947c778`, ticket **T012** (màn hình 27 inch hỏng): gold `P1, escalate=true`; output `"priority": "P3", "escalate": false`. Hạ 2 mức và không chuyển cấp.
  - `d66c9dae2cea4932fe8faf5067550dcb`, ticket **T051** (hỏi đổi số điện thoại): gold `P3`; output `"priority": "P1"`. Câu hỏi thông tin bị đẩy lên P1.
- **Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký** (`submission/evidence/cp2-immutability.txt`): đổi `temperature: 0.2 → 0.3` rồi chạy `eval --label production` thì CLI dừng (exit 1): *"File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến…"*. Em hoàn tác bằng `git checkout -- release/bundles/v1.yaml`, và `status` lại hiện `production -> v1 sha256:417e8368e80dc27a`. Đây là hành vi đúng: version là bất biến, còn nhãn `production` mới là thứ di động. Nếu sửa tại chỗ được thì "v1" lúc 9h và "v1" lúc 23h là hai thứ khác nhau. Khi đó không ai biết production đang chạy gì, và rollback về v1 không khôi phục được đúng hành vi cũ (đúng tình huống slide §1). Muốn thay đổi thì tạo bundle mới, nó sẽ có digest và version mới.

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE** (`submission/evidence/cp3-gate-inconclusive.txt`, `submission/reports/gate-cp3-inconclusive.json`):
  `eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`, sau đó `gate --baseline eval-v1-417e8368.json --candidate eval-v1-limit10.json`, ra **INCONCLUSIVE** (exit 2). Lý do: `candidate: n=10 < min_samples=15`. Đáng chú ý, trên 10 ticket này score chỉ 56.7% (thấp hơn baseline 6.7 điểm) dù **cùng một bundle**. Với cỡ mẫu nhỏ, chênh lệch đó là nhiễu do chọn mẫu. Gate trả FAIL ở đây sẽ là kết luận sai, nên phải dừng ở "chưa đủ bằng chứng".
- **Lần thử với bundle `scratch/`** (`submission/evidence/cp3-gate-scratch.txt`):
  - `scratch/v1-temp.yaml` = v1 với `temperature 0.9` (`diff`: chỉ `params` khác, digest `sha256:a20cae0b039ee835`). Eval: score 55.0% (cat 75, pri 30, esc 60), json_valid 95%. Gate ra **FAIL** (exit 1):
    - `[OK] json_valid_rate 0.95 >= 0.95`, `[OK] tool_error_rate 0 <= 0.05`
    - `[X] score_drop 0.0833 <= 0.02`
    - `[OK] p95_latency_ratio 1.0056 <= 1.3`, `[OK] cost_ratio 1.0 <= 2.0`
  - Thử thêm `scratch/v1-temp06.yaml` (temperature 0.6): score 61.7%, `score_drop = 0.0167 <= 0.02`, nên gate ra **PASS**. Kết luận: temperature cao làm tụt độ chính xác (mock phạt `(temp-0.3)*0.2` vào xác suất đúng). Ở 0.6 mức tụt còn nằm trong sai số cho phép 2 điểm, ở 0.9 thì vượt. Cả hai trường hợp đều không bị check tuyệt đối nào bắt.
- **INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:** FAIL nghĩa là **đủ bằng chứng** và bằng chứng cho thấy candidate tệ hơn. INCONCLUSIVE nghĩa là **chưa đủ bằng chứng** để kết luận gì: n nhỏ, judge chưa chấm đủ (coverage < 0.9), thiếu metric, hoặc baseline không chia được. Coi INCONCLUSIVE là PASS tức là "không thấy lỗi vì không nhìn" và cho bản chưa được kiểm chứng lên production. Ví dụ ở CP4: `--judge-timeout 0.3` làm coverage = 65%, và trên 13 ticket được chấm, *baseline* v1 lên 66.7% thay vì 63.3%. Số liệu đã lệch chỉ vì thiếu chấm. Vì vậy hành động đúng với INCONCLUSIVE là **paused** (chờ chấm đủ hoặc chạy lại), không phải promote, và cũng không phải blocked vĩnh viễn như FAIL.
- **Vì sao `score_drop` so với baseline:** chất lượng chấp nhận được là "không tệ hơn cái đang chạy", không phải "trên một con số cố định". `scratch/v1-temp.yaml` tụt 8.3 điểm so với production (63.3% → 55.0%), nhưng mọi check tuyệt đối vẫn xanh (json_valid đúng bằng ngưỡng 0.95, tool_error 0). Một ngưỡng score tuyệt đối thấp (ví dụ 50%) sẽ cho qua, còn ngưỡng cao (ví dụ 70%) thì chặn luôn cả v1 đang chạy. So với baseline trên **cùng bộ ticket, cùng dataset version** thì loại được ảnh hưởng của độ khó dữ liệu, và bắt được trường hợp "tụt vài điểm nhưng vẫn trên ngưỡng". Mock cố định seed theo ticket nên khác biệt chỉ đến từ bundle.

## 5. CP4 — Candidate và phát hành

- **Bạn sửa gì trong `v2.yaml`, nhắm vào điểm yếu nào ở CP2:** chỉ sửa `prompt`, giữ nguyên model `logix-mini`, `temperature 0.2`, `max_tokens 256` và tool `lookup_order(order_id)` (`diff`: chỉ `prompt`, digest `sha256:47a0eb5193d2c540`). Nhắm vào **priority 40%**:
  1. Thay dòng "priority là P1, P2 hoặc P3" bằng **luật phân mức**: `P1:` VIP/doanh nghiệp, hàng giá trị cao, trễ quá 3 ngày; `P2:` sự cố đơn thường cần xử lý trong ngày; `P3:` hỏi thông tin / không gấp.
  2. Thêm **luật escalate** có điều kiện: escalate = true *khi* priority P1 hoặc khách đòi bồi thường/khiếu nại lên cấp trên.
  3. Thêm **một dòng `Ví dụ:`** output JSON mẫu.
  Commit message: *"v2: thêm luật P1/P2/P3, luật escalate và ví dụ JSON (priority v1 chỉ đạt 40%)"*. Em cố ý giữ các luật ngắn để không đẩy cost/latency (tính theo độ dài prompt) lại gần giới hạn policy.
- **Metric v1 → v2** (`submission/reports/rel-e036cee0d0-baseline.json` / `rel-e036cee0d0-candidate.json`):

| Metric | v1 | v2 |
|---|---|---|
| score | 63.3% | **85.0%** (+21.7 điểm) |
| category / priority / escalate | 85.0% / 40.0% / 65.0% | 90.0% / **80.0%** / 85.0% |
| json_valid / tool_error | 95.0% / 0.0% | 95.0% / 0.0% |
| p95 latency | 1073.6 ms | 1116.8 ms (×1.040) |
| cost / item | $0.000064 | $0.000080 (×1.250) |

  Priority tăng gấp đôi (40% → 80%) nhờ luật P1/P2/P3. Escalate +20 điểm nhờ luật escalate. Category +5 điểm nhờ dòng ví dụ.
- **Đánh đổi cost/latency so với giới hạn trong policy:** prompt dài hơn (thêm khoảng 5 dòng) nên prompt token tăng. Cost/item tăng 25% (`cost_ratio 1.25` so với giới hạn `2.0`, còn dư 75 điểm %). p95 tăng 43 ms (`p95_latency_ratio 1.04` so với `1.3`). Score đổi lại +21.7 điểm, nên là đánh đổi rất có lợi. Em không đổi sang `logix-pro`: bảng giá mock cho thấy input đắt gấp khoảng 16 lần và chậm hơn base khoảng 600 ms, nên sẽ vỡ `cost_ratio` và `p95_latency_ratio` dù chỉ +3 điểm chính xác.
- **Thử trước bằng CI:** `python src/run.py ci --candidate release/bundles/v2.yaml` ra PASS, exit 0 (`submission/evidence/cp4-ci-v2.txt`).
- **Release `paused` và `promoted`:**
  - `release --candidate release/bundles/v2.yaml --judge-timeout 0.3`, **PAUSED**, release **`rel-d1e7caf9f2`**. Gate INCONCLUSIVE vì `judge_coverage=0.650 < 0.9` (cả baseline và candidate). Production vẫn là v1. Evidence: `submission/evidence/cp4-release-paused.txt`, `submission/reports/rel-d1e7caf9f2-{baseline,candidate,gate}.json`.
  - `release --candidate release/bundles/v2.yaml`, **PROMOTED**, release **`rel-e036cee0d0`**. Gate PASS, production chuyển v1 → v2. Evidence: `submission/evidence/cp4-release-promoted.txt`, `submission/reports/rel-e036cee0d0-{baseline,candidate,gate}.json`.
  - Audit: dòng 1 `INCONCLUSIVE paused v2 -> production v1`, dòng 2 `PASS promoted v2 -> production v2`.
- **Link PR có check `eval-gate` xanh:** https://github.com/vminh21/K5-Track2-DAY26-NguyenVanMinh-2A202603771-LLMOps-AgentOps-Release-Observability/pull/1 (check `eval-gate / gate (pull_request)` thành công. Log CI: 13 test pass; `baseline v1 sha256:417e8368e80dc27a`, `candidate v2.yaml sha256:47a0eb5193d2c540`, GATE PASS). Đã merge vào `main`. Ảnh: `submission/evidence/cp4-pr-green.jpg`.
- **So sánh trace v1 và v2 trên cùng một ticket** (cùng release `rel-e036cee0d0`, version `v1-417e8368` và `cand-47a0eb51`; ảnh `submission/evidence/cp4-trace-v1-T012.jpg` và `cp4-trace-v2-T012.jpg`):
  - **T012** (gold `hang_hong / P1 / escalate true`): v1 `5779ca32e065c23b1b8f167d945ebbc3`, output `"priority": "P3"`; v2 `989482da87dc9bdcc764ed32e0dfc1e0`, output `"priority": "P1"`.
  - **T033** (gold `hang_hong / P1 / true`): v1 `2c4743fd1840abf0f745c00f9d73f6d8`, output `P3, escalate false`; v2 `f0465cb4ecca8067049e2519fe81d52c`, output `P1, escalate true`, đúng cả 3 field.

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (UTC, ngày 12/12/2026; từ `release/audit_log.jsonl` và `submission/evidence/cp5-*.txt`):

| Giờ (UTC) | Sự kiện | Release id |
|---|---|---|
| 15:31:18 | `make-fault` sinh `release/bundles/v3-hotfix.yaml` từ production v2: "Tăng độ sáng tạo cho phần summary gửi khách", digest `sha256:aeb3ea4c08772492` | — |
| 15:31 | `ci --candidate v3-hotfix.yaml` ra **FAIL** (exit 1). PR trên GitHub: check `eval-gate` đỏ, không merge | — |
| 15:31:24 | `release` ra gate FAIL, **BLOCKED**. Đăng ký v3, production giữ v2 | `rel-8141f3f206` |
| 15:31:36 | Sales ép lên: `--override emergency-promotion-v1 --ticket INC-2603771`, ra **OVERRIDE-PROMOTED**, production = v3 | `rel-d3fb94541c` |
| 15:31:36 | `eval --label production` quan sát production: score 56.7%, json_valid 90%. Regression xác nhận, trace version `v3-aeb3ea4c` | run `eval-main` (`eval-v3-hotfix-aeb3ea4c.json`) |
| 15:31:40 | `rollback --to-version 2 --ticket INC-2603771`, **ROLLED-BACK**, production = v2 | `rel-050cbfa8ab` |

- **Thay đổi trong hotfix** (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`):
  ```
  Trường pinned khác nhau: ['params']
    - {"temperature": 0.2, "max_tokens": 256}
    + {"temperature": 1.3, "max_tokens": 256}
  ```
  Prompt, model và tool giữ nguyên. Commit message nói về "summary sáng tạo hơn", nhưng temperature áp dụng cho **toàn bộ** output, kể cả các field phân loại và cú pháp JSON.
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  1. **Trường bị đổi:** `params.temperature` 0.2 → 1.3 (đây là thay đổi duy nhất trong diff).
  2. **Biểu hiện trong trace** (lọc Langfuse theo version `cand-aeb3ea4c` của release `rel-8141f3f206`, so với trace v2 cùng ticket; ảnh `submission/evidence/cp5-trace-hotfix-1.jpg`, `cp5-trace-hotfix-2.jpg`):
     - `43fce5b4d6f7b2f1817a8f142125fbff`, **T002**: output `{"category": "sai_dia_chi", "priority": P3", …}`. **JSON hỏng** (thiếu dấu `"` mở trước P3; generation level WARNING "JSON không hợp lệ (finish_reason=stop)", score `json_valid = 0`). Lỗi không do bị cắt (`finish_reason=stop`) mà do sampling ở temperature > 1. Trace v2 cùng ticket `bdcd693b7771fd9af912b450a435354c` cho JSON hợp lệ.
     - `ebea5e896b9632b9e371d880aa6c68df`, **T049**: cùng kiểu hỏng `"priority": P3"`, nên cả 3 field bị chấm sai. Đây là ca P1 + escalate bị mất hoàn toàn.
     - `3af3b239654feb8dcc093d27b7dca97d`, **T025** (gold `sai_dia_chi / P2 / false`): JSON hợp lệ nhưng output `hang_hong / P1 / escalate true`, sai cả 3 field. Trace v2 `b65460146b7bada34cc465398460d532` đúng.
     - `f2d98042722fcaa515067794331063f0`, **T007** (gold `hang_hong / P1 / true`): output `hoan_tien / P2`. v2 `0bac7c120f4500db3ca258969a862578` đúng.
     - Sau override, khi quan sát production (version `v3-aeb3ea4c`), lỗi lặp lại y hệt: T002 `ad605ce095a4ab688dc3edba6796a35d`, T049 `0b276ee02e9a1e2e11101fd6bdd9e235` (JSON hỏng).
  3. **Check gate hỏng** (`submission/reports/rel-8141f3f206-gate.json`):
     - `json_valid_rate = 0.90` không đạt `>= 0.95` (2/20 output hỏng JSON, v2 chỉ 1/20).
     - `score_drop = 0.2833` không đạt `<= 0.02` (85.0% → 56.7%: category 90 → 70, priority 80 → 40, escalate 85 → 60).
     - `tool_error_rate 0`, `p95_latency_ratio 1.00`, `cost_ratio 1.00` đều đạt. Hotfix không đổi chi phí hay độ trễ nên cost/latency không phát hiện được, chỉ metric chất lượng bắt được.
  4. **Kết luận:** temperature 1.3 tăng độ ngẫu nhiên khi sinh token. Hệ quả là (a) chọn sai nhãn nhiều hơn, xóa sạch phần cải thiện priority của v2 (về lại 40% như v1), và (b) vượt ngưỡng temperature > 1.0 thì bắt đầu sinh JSON sai cú pháp.
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không?** Với hotfix của em **có, nhưng rất sát**: `json_valid_rate = 0.90 < 0.95`, chỉ hơn **1 ticket** (19/20 = 0.95 thì đã đạt). Nếu sampling may mắn hơn 1 ticket, json_valid = 0.95 thì **mọi check tuyệt đối đều xanh** (tool_error 0 ≤ 0.05), trong khi score tụt 28.3 điểm. Bằng chứng ở CP3: `scratch/v1-temp.yaml` (temperature 0.9) có json_valid đúng 0.95, tool_error 0, nên ngưỡng tuyệt đối cho qua, nhưng score tụt 8.3 điểm và chỉ `score_drop` so với baseline bắt được. Vì vậy chỉ dùng ngưỡng tuyệt đối là không đủ. Phần lớn thiệt hại (độ chính xác phân loại) chỉ lộ ra khi so với baseline.
- **Override:** reason *"Sales yêu cầu lên hotfix summary trong tối nay; đã biết gate FAIL, chấp nhận rủi ro có giám sát"*, ticket **INC-2603771**, đường override `emergency-promotion-v1` (có trong `allowed_overrides`). Audit `rel-d3fb94541c` ghi `decision: FAIL, action: override-promoted` kèm reason và ticket, nên override không xóa được dấu vết gate FAIL. Override nên được kiểm soát thế nào:
  - Chỉ chấp nhận override có tên trong policy và bắt buộc reason + ticket. Code `decide_and_record` của em raise `ValueError` trước khi register/promote/ghi audit nếu thiếu. Test công khai kiểm `ticket=""`.
  - Cần **người phê duyệt thứ hai** (không phải người đẩy hotfix, không phải Sales), và giới hạn ai được dùng (RBAC / CODEOWNERS cho `release/`).
  - Override phải có **thời hạn** và tự động kích hoạt quan sát sau override: chạy eval production ngay. Em đã làm thủ công và thấy regression trong khoảng 5 giây. Nếu metric tụt quá ngưỡng thì auto-rollback về version trước.
  - Tốt hơn nữa là override đi qua **canary** (B1) thay vì 100% traffic, và có báo cáo hậu kiểm bắt buộc cho mỗi ticket INC.
- **Rollback:**
  - Lệnh: `python src/run.py rollback --to-version 2 --reason "Regression sau override: score 85.0% -> 56.7%, json_valid 95% -> 90%" --ticket INC-2603771`.
  - Thời gian thực hiện: **0.91 giây** (đo bằng wall-clock trong `submission/evidence/cp5-rollback-status.txt`), release `rel-050cbfa8ab`.
  - Cần gì: version đích (v2), bundle v2 còn nguyên trong registry với digest `sha256:47a0eb5193d2c540`, reason + ticket.
  - Vì sao nhanh hơn rollback code: rollback chỉ **dời nhãn `production`** sang một version bất biến đã được kiểm chứng (registry + `label_history` ghi `from 3 → to 2`, mirror nhãn sang Langfuse). Không build, không chạy lại eval, không deploy lại, không revert commit. Digest đảm bảo v2 bây giờ đúng là v2 đã qua gate lúc 15:31:12. Rollback code thì phải revert, chờ CI, build và deploy, mất vài phút tới vài chục phút, và dễ kéo theo thay đổi không liên quan.
- **Phòng ngừa:**
  1. Thêm check tuyệt đối/tương đối riêng cho **từng field** (ví dụ `priority_acc_drop_max`). Hotfix này làm priority tụt 40 điểm nhưng gate chỉ nhìn score trung bình. Kèm theo là ràng buộc cấu hình, ví dụ cảnh báo khi `temperature > 1.0` cho tác vụ cần JSON.
  2. Branch protection: check `eval-gate` là **required**, không merge PR đỏ; PR đổi `params` cần reviewer thứ hai.
  3. Override bắt buộc qua canary + auto-rollback theo metric production. Thêm `policy_version` mới (gate-v2) nếu đổi ngưỡng.
  4. Khi đổi một tham số cho "phần summary", tách thành cấu hình riêng (ví dụ tách bước sinh summary) thay vì đổi temperature toàn cục.
- **Link PR có check `eval-gate` đỏ:** https://github.com/vminh21/K5-Track2-DAY26-NguyenVanMinh-2A202603771-LLMOps-AgentOps-Release-Observability/pull/2 (check `eval-gate / gate (pull_request)` thất bại. Log CI: 13 test pass; `baseline v2 sha256:47a0eb5193d2c540`, `candidate v3-hotfix.yaml sha256:aeb3ea4c08772492`, GATE FAIL ở `json_valid_rate 0.90` và `score_drop 0.2833`, exit code 1). PR đã **đóng, không merge**. Ảnh: `submission/evidence/cp5-pr-red.jpg`.

## 7. Bonus

- **B1 — Canary** (`src/lab/canary.py`, `tests/test_my_canary.py`, 4 test pass):
  - `assign`: session đã có cohort thì luôn trả lại cohort cũ; session mới thì `canary` khi chưa abort và `bucket(session_id) < canary_percent`, rồi lưu lại. `abort`: `aborted=True`, `canary_percent=0`, trả danh sách session đang ở canary, sắp xếp tăng dần, để drain.
  - Các test em tự viết:
    1. `test_ramp_does_not_move_open_sessions`: 400 session mở ở 5%, rồi tăng 25% → 50% → hạ 0%, mỗi mức gọi `assign` 3 lượt. Cohort phải giữ y nguyên.
    2. `test_new_sessions_follow_current_percent`: session mới theo đúng bucket và tỉ lệ hiện tại.
    3. `test_abort_drains_canary_and_routes_new_sessions_to_stable`: danh sách drain đúng, đủ và đã sắp xếp. Session đang mở không bị cắt ngang. Session mới về stable kể cả khi set lại 100% sau abort.
    4. `test_end_session_releases_assignment`.
  - Em đã **kiểm chứng test bắt được lỗi**: tạm sửa `assign` thành bốc thăm lại mỗi lượt, thì test 1 và 3 **fail**. Sau đó em hoàn tác.
  - **Vì sao hash ổn định theo session_id vẫn chưa đủ:** hash cho bucket cố định (ví dụ 17), nhưng quyết định là `bucket < tỉ lệ hiện tại`. Nếu mỗi lượt lại so với tỉ lệ *hiện tại*, thì khi tăng 5% → 25%, mọi session có bucket 5–24 đang mở **đổi từ stable sang canary giữa ticket**. Khi abort về 0%, mọi session canary bị đẩy về stable giữa chừng. Một hội thoại nhiều lượt sẽ chạy trên hai bundle khác nhau (prompt hoặc tool schema khác), gây trả lời mâu thuẫn và làm bẩn số liệu so sánh canary với stable. Phải **ghi nhớ assignment** lúc mở session (sticky), và chỉ áp tỉ lệ mới cho session mới.
- **B2 — Drift** (`src/lab/drift.py`, `submission/evidence/b2-drift.txt`, `submission/reports/eval-v2-peak.json`):
  - Phân phối category, bộ của em → cao điểm: giao_tre 25.0% → **57.5%**, hang_hong 30.0% → **5.0%**, sai_dia_chi 20.0% → 17.5%, hoan_tien 10.0% → 10.0%, khac 15.0% → 10.0%. **PSI = 0.7422, mức `drift`** (> 0.2). Chủ yếu do giao_tre tăng gấp 2.3 lần (đóng góp ≈ 0.27) và hang_hong giảm 6 lần (đóng góp ≈ 0.45). Kiểm tra: `psi(e, e) = 0`.
  - **Metric production có đổi dù bundle không đổi:** cùng v2 (`sha256:47a0eb5193d2c540`), trên dữ liệu cao điểm `ds-9990a08099`:

    | | score | category | priority | escalate | json_valid | p95 |
    |---|---|---|---|---|---|---|
    | v2, dữ liệu thường | 85.0% | 90.0% | 80.0% | 85.0% | 95.0% | 1116.8 ms |
    | v2, cao điểm | 83.3% | **80.0%** | 85.0% | 85.0% | **90.0%** | 1119.2 ms |

    Score chỉ giảm 1.7 điểm nhưng thành phần thay đổi: category −10 điểm, json_valid −5 điểm, xuống dưới ngưỡng 0.95 của policy. Priority lại +5 điểm. Nếu nhìn score trung bình sẽ tưởng "ổn". Lưu ý mock seed theo ticket và chỉ có 20 mẫu, nên các chênh lệch ±5–10 điểm ở đây còn nhiễu. Ý chính là drift đầu vào làm metric production dịch chuyển **mà không có release nào**, nên không thể quy regression cho bundle nếu chưa kiểm tra drift.
  - **Ngưỡng cảnh báo đề xuất (tránh báo động giả):**
    - Tính PSI trên **cửa sổ trượt đủ lớn** (≥ 200 ticket hoặc 1 ngày), không tính trên vài chục ticket. Với 20 ticket, một ticket đổi category đã làm PSI nhảy đáng kể.
    - Dùng 3 mức: **< 0.1 bỏ qua; 0.1–0.2 `watch`** (ghi nhận, không page); **> 0.2 cảnh báo**, nhưng chỉ khi **liên tiếp ≥ 2 cửa sổ**, và chỉ page on-call khi **kèm** metric chất lượng tụt (ví dụ json_valid < 0.95 hoặc score tụt > 2 điểm so với baseline trên cửa sổ đó).
    - Mùa cao điểm biết trước (lễ, sale) thì dùng **baseline theo mùa** (so với cao điểm năm trước) để PSI cao không gây báo động giả. Khi drift kéo dài thì bổ sung ticket cao điểm vào bộ eval của gate.

## 8. Khó khăn và cách xử lý

1. **Gemini 429 ở CP1** (12/12/2026 ~15:27–15:28 UTC). Lần chạy đầu với `GEMINI_MODEL=gemini-3.6-flash` kết thúc bằng `429 RESOURCE_EXHAUSTED … generate_content_free_tier_requests, limit: 5 … Please retry in 57s` (vượt 5 request/phút của free tier, vì script gọi khoảng 8 request LLM liên tiếp). Log lỗi (không có key): `submission/evidence/cp1-error-429-gemini-3.6-flash.txt`. stdout lần đó bị đệm nên log không cho biết chính xác bước nào nhận 429. Trên Langfuse lần chạy đó vẫn sinh 4 trace (`5c6042d1…`, `5c79b515…`, `dc2e2b30…`, `cafa7805…`). Em **không dùng** 4 trace này làm bằng chứng vì lần chạy không hoàn tất. Cách xử lý: chờ 60 giây rồi chạy lại toàn bộ với `GEMINI_MODEL=gemini-3.5-flash-lite` (quota cao hơn, theo gợi ý trong `.env.example`) và `PYTHONUNBUFFERED=1`. Lần này chạy thành công (`cp1-run.txt`, lúc 15:29), và 4 trace ở mục 2 lấy từ lần chạy này.
2. **Langfuse 401 "Invalid credentials. Confirm that you've configured the correct host."**: project của em ở vùng **US** nhưng `.env` để `LANGFUSE_BASE_URL=https://cloud.langfuse.com` (EU). Đổi sang `https://us.cloud.langfuse.com` thì `auth_check()` ra `True`.
3. **Langfuse Cloud đã gỡ API v3 `GET /api/public/traces`** (trả HTTP 410 `LANGFUSE_V3_API_REMOVED`, gỡ từ 16/11/2026). Việc gửi trace qua OTel không ảnh hưởng. Để tra trace id của CP1, em chuyển sang `GET /api/public/v2/observations?fields=core,basic&fromStartTime=…` rồi gom theo `traceId`.
4. **Tránh ghi đè report baseline**: `eval --bundle release/bundles/v1.yaml --limit 10` mặc định ghi vào cùng tên `eval-v1-417e8368.json` với baseline CP2. Em luôn dùng `--out` cho lần `--limit 10`, cho các bundle scratch và cho lần `--dataset peak`.
5. **Không thể "làm lại" audit**: `release` luôn register và ghi audit, mà audit không được sửa tay. Vì vậy em thử v2 bằng `ci` (không ghi gì) cho tới khi PASS rồi mới `release`, để audit sạch đúng thứ tự `paused → promoted → blocked → override-promoted → rolled-back`.
6. **Python 3.15 mặc định trên máy** chưa chắc có wheel cho google-adk, nên em tạo venv bằng `python3.12`.
7. **Thứ tự PR trên GitHub**: CI chạy `ci` dựa trên `release/registry.json` trong nhánh PR. Để PR v2 so với đúng production v1, em commit registry ở trạng thái sau CP2 (production = v1) trước khi mở PR v2, rồi mới commit registry cuối (production = v2) trước PR v3-hotfix.

## 9. Tự đánh giá

| Tiêu chí | Tự chấm | Ghi chú |
|---|---:|---|
| C1 — Trace ADK | 10/10 | đủ 4 trace + giải thích `run_async` (cần ảnh chụp) |
| C2 — Release unit & baseline | 15/15 | digest test pass, registry + report v1 có trace, field yếu nhất + 3 trace |
| C3 — Eval gate | 25/25 | test gate pass + tự kiểm các biên (thiếu key/None, INCONCLUSIVE ưu tiên hơn FAIL, baseline cost 0, tụt 3 điểm trên ngưỡng ra FAIL, đúng 2 điểm ra PASS) |
| C4 — Candidate & phát hành | 20/20 | v2 PASS (+21.7 điểm), paused → promoted; cần ảnh PR xanh |
| C5 — Sự cố hotfix | 20/20 | blocked → override (reason + ticket) → rolled-back, production cuối là v2; cần ảnh PR đỏ |
| C6 — Báo cáo & nộp bài | 10/10 | khi đã đủ ảnh/link và nộp LMS |
| **Tổng** | **100/100** | |
| B1 — Canary | 5/5 | 4 test, đã kiểm test fail khi bốc thăm lại |
| B2 — Drift | 5/5 | PSI 0.7422 + metric peak + đề xuất ngưỡng |

- **Điều em học được nhiều nhất:** "đạt ngưỡng" không có nghĩa là "an toàn để phát hành". Hotfix của em và bundle scratch temperature 0.9 cho thấy một bản có thể giữ mọi metric tuyệt đối ở mức xanh (json_valid đúng 0.95) mà vẫn làm tụt 8 đến 28 điểm chất lượng. Chỉ việc so với baseline trên cùng bộ dữ liệu, cùng với version bất biến có digest, mới cho phép vừa chặn đúng vừa rollback trong 1 giây.

## 10. Tài liệu tham khảo

- Tài liệu đã dùng: slide Day26 (§1–§5); `README.md`, `CHECKPOINTS.md`, `RUBRIC.md` của đề; Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse về migration API v3 → `GET /api/public/v2/observations`; tài liệu rate limit Gemini API.
- Công cụ AI đã dùng: **Claude Code (Claude Opus 5.5)**. Em dùng để đọc đề, gợi ý cài đặt các TODO (`compute_digest`, `decide`, `decide_and_record`, `assign`/`abort`, `psi`, TODO 2–7 CP1), viết test canary, chạy CLI theo đúng thứ tự checkpoint và soạn nháp báo cáo này từ report/log của chính lần chạy. Em đã đọc lại code, kiểm tra từng số liệu với report JSON và chịu trách nhiệm về nội dung.
