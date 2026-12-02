# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Trần Văn Tuấn · **MSSV:** 2A202604092 · **Provider / model:** `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`

## 0. Đọc repo (mục 0.1)

1. Vì sao benchmark công bằng giữa các hệ thống? Token của các thread song song được cộng vào đâu?

Các hệ thống RAG dùng chung câu hỏi, hàm generate() và prompt trả lời; khác nhau chủ yếu ở cách tạo context. run_one() đo usage của hệ thống rồi reset trước khi chấm, nên lời gọi judge không tính vào chi phí hệ thống. Các thread song song cộng usage về bộ đếm cha qua _merge() trong llm.imap()

2. Metadata của một trang trong `data/raw/`; `prev/next`, `links`, `symbols` dùng ở phần nào?

được agentic dùng khi follow links; symbols được graph biến thành node/cạnh MENTIONS và MEMBER_OF. prev hiện có trong metadata nhưng mình không thấy code trong kb/ sử dụng trực tiếp. Lưu ý: deterministic_layer() hiện chưa dùng next metadata để tạo NEXT đúng như mong đợi 

3. Các loại câu hỏi trong `questions.json`; loại nào bạn đoán flat RAG sẽ thua (ghi lại để đối chiếu ở mục 7)?

loại multi-hop flat Rag sẽ thua
## 1. Khám phá corpus

| Section | Số trang |
|---|---|
| about | 5 |
| basics | 8 |
| best-practices | 7 |
| examples | 13 |
| features | 12 |
| graph-nexus | 3 |


Trang dài nhất / ngắn nhất: graph-nexus-timeline-js-api / examples-teammessages · Số cặp gần trùng: 16 · Top symbol: Chart.load

Nhận xét (2–4 câu): đặc điểm nào làm chunk-level retrieval khó?
Chunk-level retrieval khó chủ yếu vì mất ngữ cảnh khi cắt nhỏ văn bản. Khi tài liệu bị chia thành các chunk độc lập, mỗi đoạn có thể chứa đại từ, tham chiếu hoặc thuật ngữ viết tắt mà chỉ hiểu được nhờ các phần xung quanh, khiến embedding của chunk không phản ánh đầy đủ ý nghĩa và dễ bị bỏ sót hoặc khớp sai. Ngoài ra, việc chọn kích thước chunk luôn là sự đánh đổi: chunk quá nhỏ thì thiếu thông tin, quá lớn thì loãng nội dung và nhiễu. Cuối cùng, câu trả lời thường nằm rải rác ở nhiều chunk khác nhau (multi-hop), trong khi retriever chỉ chấm điểm từng chunk riêng lẻ nên khó gom đủ bằng chứng cần thiết.

## 2. Chunking, BM25, flat RAG

| Câu hỏi | Gold page | `fixed` top-6 có gold? | `heading` top-6 có gold? |
|---|---|---|---|
| q1 | graph-nexus-integrations-webgl | có | có |
| q6 | ["graph-nexus-features-self-links", "graph-nexus-features-graph-centrality"] | có | có |
| q9 | ["graph-nexus-basics-map-mode", "graph-nexus-basics-combos"] | 1/2 trang| 1/2 trang|
| q11 | ["graph-nexus-features-pdf-export", "graph-nexus-about-security", "graph-nexus-integrations-third-party-libraries"] | 2/3 trang | 2/3 trang |
| q14 | ["graph-nexus-timeline-react-migration", "graph-nexus-timeline-js-migration"] | có | có |

Hai kỹ thuật này giúp BM25 vì BM25 chỉ khớp theo từ khóa chính xác (lexical match), nên nó phụ thuộc hoàn toàn vào việc văn bản và truy vấn được chia thành các token giống nhau.

Tokenizer tách camelCase: Một định danh như getUserProfile nếu giữ nguyên sẽ là một token duy nhất, và truy vấn "user profile" sẽ không khớp được với nó. Khi tách thành get, user, profile (có thể kèm cả dạng gốc), BM25 mới nối được ngôn ngữ tự nhiên của người dùng với tên hàm, biến, class trong code. Cách này cũng áp dụng tương tự cho snake_case hay kebab-case.

Breadcrumb: Đây là đường dẫn ngữ cảnh của chunk, ví dụ tên file > class > method hoặc chương > mục > tiểu mục, được gắn vào đầu chunk trước khi lập chỉ mục. Nhờ đó chunk mang thêm các từ khóa mà bản thân nội dung không chứa (tên module, tên class bao ngoài, tiêu đề mục), bù lại phần ngữ cảnh bị mất khi cắt nhỏ. Một đoạn code chỉ có thân hàm validate() vẫn có thể được tìm thấy bằng truy vấn "auth module validate" nhờ breadcrumb.

## 3. Agentic loop

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 | 1 | `search ban đầu → judge sufficient=true → answer` | Đủ bằng chứng ở bước 1 |
| Câu export SVG | 4 | `search → open_page(chart-export) → follow_links(chart-export) → search(CSS)` | Max bước hoặc không xác nhận đủ |
| q24 | 3 | `search → search → search` | Hành động lặp không thêm evidence mới |

Agentic tốn thêm bao nhiêu lời gọi LLM / token so với flat?
Agentic: 2845 token vào / 383 token ra.
Flat: 1587 token vào / 230 token ra.
Chênh: +1258 token vào, +153 token ra và +1.2 lời gọi/câu.
Tuy nhiên chi phí agentic 0.0050 USD/câu, thấp hơn flat 0.0055 USD/câu vì judge dùng model fast.

## 4. Compiled wiki

- Dòng `CONFLICT:` tìm được (trích nguyên văn) và kết quả kiểm tra trên trang gốc:
- Mâu thuẫn PDF:
  - Trang PDF nói: **"None. The PDF writer is built into Nexus"**  
    [graph-nexus-features-pdf-export].
  - Trang Security nói: **"Using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins"**  
    [graph-nexus-about-security].
  - Trang Third-party Libraries xác nhận PDF export sử dụng **PDFKit** và **SVG-to-PDFKit**  
    [graph-nexus-integrations-third-party-libraries].
  - Kiểm chứng trên trang gốc cho thấy đây là xung đột thật: một trang ghi không cần thư viện ngoài, hai trang khác coi PDFKit là plugin bắt buộc/tùy chọn.
  - Wiki trả lời đúng câu q11 bằng cách ghi nhận trạng thái: PDF export cần PDFKit hoặc SVG-to-PDFKit tùy trường hợp, trong khi core library không có dependency bắt buộc.

- Chi phí index wiki (`out/index_costs.json`): 122 lời gọi, 333560 token vào / 102174 token ra.

## 5. Knowledge graph

| Loại node / quan hệ | Số lượng | Lớp |
|---|---:|---|
| Symbol | 266 | Deterministic |
| Feature | 213 | LLM |
| Option | 143 | LLM |
| Page | 110 | Deterministic |
| Value | 101 | LLM |
| Method | 75 | LLM |
| Component | 66 | LLM |
| Library | 56 | LLM |
| Mode | 38 | LLM |
| Event | 29 | LLM |
| Section | 11 | Deterministic |
| Object | 11 | Deterministic |
| MENTIONED_IN | 1242 | Derived |
| RELATED | 668 | Derived |
| MENTIONS | 434 | Deterministic |
| MEMBER_OF | 256 | Deterministic |
| CONFIGURED_BY | 234 | LLM |
| REQUIRES | 224 | LLM |
| PART_OF | 160 | LLM |
| IN_SECTION | 110 | Deterministic |
| NEXT | 99 | Deterministic |
| ALTERNATIVE_TO | 81 | LLM |
| DEFAULT_IS | 80 | LLM |
| INCOMPATIBLE_WITH | 48 | LLM |
| IGNORES | 42 | LLM |
| REPLACED_BY | 19 | LLM |

- Tỉ lệ triple bị loại: sai ontology 0%, sai evidence 0%.
- 3 triple hữu ích nhất: 
circular combos -[DEFAULT_IS]-> lens
EigenCentrality -[IGNORES]-> link direction
degrees -[IGNORES]-> self links
- 1 triple sai lọt qua bộ lọc, và vì sao lọt: graph.load -[ALTERNATIVE_TO]-> chart.serialize.

## 6. GraphRAG

- q11: Subgraph ban đầu gồm 239 node/454 cạnh, với 4 seed: `PDF export`, `require`, `export`, `Nexus`. Các trang gold lọt vào subgraph là `graph-nexus-features-pdf-export`, `graph-nexus-about-security`, `graph-nexus-integrations-third-party-libraries`. Flat top-6 cũng tìm được cả ba trang gold này, nhưng thêm `chart export`, `architecture` và trang `Nexus`.
- Bỏ hub cut-off (`HUB_DEGREE=40`) làm subgraph tăng từ 239 node/454 cạnh lên 374 node/798 cạnh. Câu trả lời vẫn đúng trọng tâm PDFKit/SVG-to-PDFKit, nhưng context rộng hơn và có thêm trang cài đặt, nên dễ nhiễu hơn.

## 7. Benchmark

Dán bảng chính từ `out/benchmark.md`:

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 14% | 0% | 4.88 | 1.0 | 80 / 465 | 0.0048 | 0 |
| flat | 90% | 93% | 2.50 | 1.0 | 1587 / 230 | 0.0055 | 0 |
| agentic | 92% | 92% | 3.96 | 2.2 | 2845 / 383 | 0.0050 | 0 |
| wiki | 68% | 98% | 2.42 | 1.0 | 4266 / 217 | 0.0107 | 0 |
| graph | 44% | 0% | 3.02 | 1.0 | 5376 / 149 | 0.0122 | 0 |
| hybrid | 94% | 92% | 3.30 | 1.0 | 6248 / 225 | 0.0147 | 0 |


1. Hệ thống thắng ở từng loại câu: hybrid thắng tổng thể với accuracy 94%; hybrid đạt 100% ở cross-component và single-hop, 88% ở multi-hop. Flat đạt 90%, đứng đầu về cost hiệu quả và cân bằng recall 93%; agentic đạt 92% với 96% ở single-hop, nhưng tăng latency so với flat. Wiki thắng recall 98% nhưng accuracy chỉ 68%; graph có recall 0% và accuracy 44%, nên không phù hợp như hệ thống đứng độc lập.
2. Recall không giải thích đơn lẻ accuracy. Ví dụ q11 có flat recall 100% nhưng chỉ score 0.5 vì câu trả lời chọn phía PDFKit mà không nêu rõ trang PDF Export cũng nói "no dependencies", tức lấy đủ trang nhưng thiếu xử lý mâu thuẫn. Ngược lại, wiki có recall 98% nhưng chỉ accuracy 68% vì ngữ cảnh biên dịch có thể làm mất chi tiết hoặc đổi trọng tâm câu trả lời.
3. Điểm hoà vốn tính theo chi phí index cộng chi phí truy vấn. Wiki: index 0.7535 USD, chênh 0.0052 USD/câu so với flat, tương đương khoảng 145 câu chỉ để hoà chi phí index; đổi lại wiki giảm 22 điểm phần trăm accuracy (68% so với 90%), nên không hoà vốn trên corpus này. Graph: index 1.4235 USD, chênh 0.0067 USD/câu so với flat, tương đương khoảng 213 câu; accuracy chỉ 44%, thấp hơn flat 46 điểm phần trăm, nên cũng không hoà vốn. Hybrid không có dòng indexing riêng trong benchmark; nếu tính tiếp thu index graph 1.4235 USD thì chênh 0.0092 USD/câu so với flat cần khoảng 155 câu để hoà chi phí.
4. Kiểm tra tay 5 câu q11, q17, q19, q24, q25: đồng ý với judge 4/5. q17, q19, q24, q25 đều đúng; riêng q11 judge chấm 0.5 vì flat nêu PDFKit nhưng không nêu trang PDF Export khẳng định không có dependency, và cũng không gọi rõ đó là mâu thuẫn. Judge có thiên lệch có thể xảy ra vì generator và judge cùng dùng strong model, nên cùng hiểu sai hoặc thiên về cách diễn đạt; vẫn cần đối chiếu expected và nguồn gốc.

Giới hạn: mẫu chỉ có 25 câu và chạy một lần, nên kết quả không chứng minh tính tổng quát. Giá strong/fast trong bảng được ghi là 2/10 và 0.1/0.5 USD/million tokens; phần benchmark ghi đây là giá đã ghi/khả năng là placeholder theo cấu hình `.env`, không nên coi là giá thương mại cố định.

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn hybrid vì accuracy cao nhất (94%), đạt 100% ở cross-component và single-hop, đồng thời giữ recall 92%. Tuy nhiên, flat RAG là lựa chọn mặc định hợp lý khi ưu tiên chi phí và độ trễ: accuracy 90%, recall 93%, latency 2.50 giây và cost 0.0055 USD/câu. Agentic có thể dùng cho câu multi-hop hoặc conflict cần chứng minh đủ bằng chứng, nhưng average 2.2 lời gọi LLM và latency 3.96 giây làm nó kém kinh tế cho truy vấn đơn giản. Wiki và graph không nên dùng độc lập ở corpus này vì wiki chỉ 68% accuracy và graph 44%, dù wiki recall đạt 98%. Trong triển khai thực tế, tôi sẽ bắt đầu bằng hybrid/flat và dùng agentic chỉ khi câu hỏi cần nhiều bước hoặc phát hiện mâu thuẫn."*
