# Ollie - Personal Voice Assistant | BA Analysis

## Product Definition

**Tên sản phẩm:** Ollie  
**Loại:** Personal Voice Assistant (Trợ lý giọng nói cá nhân)  
**Nền tảng:** macOS/Linux (desktop) - Ollama local + Whisper + TTS  
**Mục tiêu chính:** Giúp người dùng cá nhân thao tác hệ thống, hỏi đáp, nghe nhạc, và kiểm tra thời tiết bằng giọng nói tiếng Việt, hoàn toàn local không cần internet cho phần core.

---

## Persona

### Primary User: "Bách - Developer muốn tự động hóa việc hằng ngày"
- **Tuổi:** 25-35 tuổi
- **Công việc:** Lập trình viên, designer, hoặc knowledge worker
- **Kỹ năng tech:** Cao (biết Linux, Python, config .env)
- **Pain points:**
  - Chán gõ bàn phím hoặc di chuột lặp lại
  - Muốn hỏi AI nhanh mà không cần mở web browser
  - Muốn nghe nhạc cục bộ mà không cần mở iTunes/Spotify mỗi lần
  - Muốn xem thời tiết không cần mở ứng dụng
  - Quan tâm privacy: dữ liệu local, không tracking
- **Motivation:**
  - "Tôi muốn một trợ lý giọng nói thật sự sử dụng được, không chỉ là demo"
  - "Tôi muốn dễ dàng bật/tắt tính năng"
  - "Tôi muốn nó trả lời nhanh và rõ ràng"
  
### Secondary User: "An - Sinh viên học AI/NLP"
- **Tuổi:** 20-25 tuổi
- **Mục đích:** Thí nghiệm với Ollama, Whisper, TTS
- **Pain points:**
  - Muốn code dễ dàng mở rộng
  - Muốn test từng module riêng biệt
  - Muốn tài liệu rõ ràng
- **Motivation:**
  - "Tôi muốn sử dụng cái này làm làm case study hoặc portfolio"

---

## User Journeys

### Journey 1: Bách khi lần đầu dùng
```
1. Download app, cài dependencies
2. App hỏi "Bạn cần cấu hình gì không?" hoặc hiển thị hướng dẫn
3. Bách chạy lệnh kiểm tra hệ thống → xem thiếu gì
4. Bách cấu hình API keys (weather, Spotify) trong app settings (không phải .env)
5. Bách bật voice mode hoặc dùng text mode để kiểm tra
6. Bách nói "Bạn làm được gì?" → app liệt kê các lệnh
7. Bách nói "Bật nhạc bài 1" → app phát nhạc
8. Bách nói "Thời tiết ở Hà Nội?" → app trả lời
9. Bách hài lòng, chạy app hằng ngày
```

### Journey 2: Bách khi gặp lỗi
```
1. Bách nói "Bạn làm được gì?" → không nghe được tiếng
2. Bách nói "Kiểm tra trạng thái" → app báo "Microphone: unavailable"
3. App gợi ý: "Kiểm tra Settings → Microphone hoặc chạy `test mic`"
4. Bách nói "Test mic" → app kiểm tra mic và báo kết quả
5. Bách thấy lỗi, fix, rồi thử lại
```

### Journey 3: Bách đổi cấu hình
```
1. Bách muốn dùng model khác (qwen3:14b thay vì qwen3:8b)
2. Bách nói "Mở settings" hoặc gõ `settings` trong CLI
3. App hiện menu: Model, Voice, Music folder, API keys, etc.
4. Bách chọn "Đổi model" → app cập nhật config, tái khởi động
5. Bách hỏi câu gì đó → model mới trả lời
```

---

## Core Features (Hiện tại)

✅ **Đang có:**
- Chat thông minh (Ollama + LLM)
- Phát nhạc cục bộ (pygame)
- Phát nhạc Spotify (với Spotify API fallback)
- Kiểm tra thời tiết (OpenWeather API)
- Ghi âm giọng nói (Whisper)
- Phát tiếng (macOS say + pyttsx3)
- CLI mode & Desktop UI (stub)
- Diagnostic system
- Status report command
- Test suite (55 tests)

❌ **Thiếu gây ảnh hưởng cao:**
1. **Onboarding & Help**
   - Không có "bạn làm được gì?" command
   - Không có hướng dẫn khi startup lần đầu
   - Không có help menu trong app

2. **System Health & Self-Healing**
   - Không có lệnh "test mic", "test speaker", "test voice"
   - Không có gợi ý fix error (chỉ báo lỗi, không biết làm sao)
   - Lỗi không consistent (má thường chỉ in console)

3. **User Settings & Personalization**
   - Cấu hình chỉ dùng .env (khó sử dụng)
   - Không có "settings mode" trong app
   - Không lưu preference (giọng nói, model, etc.)

4. **Session Management**
   - Không có lịch sử hội thoại
   - Không có ability "nhớ" lần trước tôi hỏi cái gì
   - Mỗi lần restart là mất context

5. **Voice Quality**
   - Chưa tối ưu prompt cho voice interaction (chỉ optimize cho text)
   - Chưa có "repeat last response" khi không nghe rõ
   - Chưa có lựa chọn giọng nói tiếng Việt/Anh rõ ràng

6. **Spotify Integration**
   - Khó cấu hình Spotify credentials
   - Không có flow xác thực OAuth (fallback chỉ mở URL)
   - Không nhận diện thiết bị phát hiện tại

7. **Error Handling & UX**
   - Lỗi không consistent giữa các module
   - Không có "retry" logic tự động
   - Message error quá kỹ thuật

8. **Testing & Documentation**
   - Chưa có document cho BA features
   - Chưa có end-to-end scenarios
   - Chưa có user acceptance tests

---

## Feature Backlog (MoSCoW Prioritization)

### MUST HAVE (Sprint 0-1) - Dùng được sau 2 tuần
```
1. Help Command (bạn làm được gì?)
   - User nói: "Bạn làm được gì?"
   - App: "Tôi có thể: 1. Chat, 2. Phát nhạc, 3. Xem thời tiết, ..."
   - AC: command được test, response ngắn gọn (<100 ký tự)

2. System Health Check (trạng thái hệ thống)
   - User nói: "Kiểm tra trạng thái"
   - App: tóm tắt: Ollama ready?, Mic ready?, Speaker ready?, etc.
   - AC: <50 ký tự, nghe tự nhiên không quá dài

3. Onboarding Flow (lần đầu khởi động)
   - App: "Xin chào, tôi là Ollie. Bạn cần cấu hình gì không?"
   - Nếu voice mode fail → tự động chuyển text mode
   - AC: rõ ràng, không confuse user

4. Settings Menu (cấu hình trong app)
   - User gõ: `settings` hoặc nói: "Mở settings"
   - Menu text-based: (1) Đổi model, (2) Voice settings, (3) Weather key, etc.
   - AC: lưu vào file config (không phải .env), restart app để apply

5. Better Error Messages (lỗi rõ + gợi ý)
   - Mỗi lỗi bây giờ: "Lỗi ...: [kỹ thuật]"
   - Nên là: "[Lỗi tên] - [Gợi ý fix tương ứng]"
   - AC: 5 loại lỗi chính được map → fix suggestion

6. Diagnostic Shortcuts (test nhanh)
   - User: "Test mic" → app kiểm tra microphone và báo kết quả
   - User: "Test speaker" → app phát tiếng test
   - User: "Test Ollama" → app check Ollama connection
   - AC: mỗi test có result rõ (✓ Pass / ✗ Fail)
```

### SHOULD HAVE (Sprint 2-3) - Tính năng cần cho usability tốt
```
7. Conversation History (lịch sử hội thoại)
   - App lưu last 10 conversations vào file (~/.ollie_history.json)
   - User: "Hôm nay tôi hỏi cái gì?" → app liệt kê
   - AC: history append-only, max 10 sessions, không slow down app

8. Voice Optimization for Input (tối ưu nhận input)
   - Whisper settings: adjust confidence threshold
   - If unclear → app asks "Bạn nói gì? Tôi không hiểu rõ, hãy lặp lại"
   - AC: test với accented Vietnamese

9. Spotify OAuth Flow (Spotify hợp lệ)
   - Thay thế fallback URL bằng OAuth device flow
   - User: "Spotify login" → app hướng dẫn
   - AC: full Spotify auth, device selection

10. Session Memory (nhớ context ngắn hạn)
    - App nhớ last 3 messages trong session
    - User: "Chuyện tôi nói hôm nay" → app liệt kê
    - AC: memory clear khi exit app

11. Shortcut Commands (lệnh nhanh custom)
    - User config: "Hỏi thời tiết" = "thời tiết hà nội"
    - User config: "Nhạc yêu thích" = "phát nhạc bài 1"
    - AC: customizable via settings, persist

12. Retry Logic (tự động retry)
    - Nếu Ollama timeout → retry 1 lần
    - Nếu Whisper timeout → timeout graceful
    - AC: max 1 retry, không loop vô tận
```

### COULD HAVE (Sprint 4+) - Tính năng mở rộng
```
13. Multi-language Support (tiếng Anh + Anh)
    - User: "Switch to English" → app chuyển language
    - AC: 80/20 rule - chỉ core commands được dịch

14. Emotion/Personality Toggle (cá nhân hóa giọng điệu)
    - User: "Professional mode" vs "Friendly mode"
    - AC: adjust system prompt tương ứng

15. Daily Briefing (báo cáo hằng ngày)
    - User: "Morning briefing" → app nói weather, time, etc.
    - AC: customizable items

16. Smart Music Shuffle (nhạc thông minh)
    - User: "Phát nhạc random" → app shuffle playlist
    - AC: true shuffle, không repeat trong 1 session

17. Podcast Integration (nghe podcast)
    - User: "Phát podcast [tên]"
    - AC: integrates with podcast feed (nếu có time)

18. Desktop GUI Improvements (UI đẹp hơn)
    - Hiện transcript realtime
    - Visualizer khi đang nghe
    - AC: nice-to-have, không block release
```

### WON'T HAVE (Out of scope)
```
- Cloud sync (user data) - để local
- Multiple profiles - chỉ focus 1 user
- Smart home control - out of scope
- Multi-device - local only
- Web interface - desktop app only
```

---

## Roadmap & Milestones

### Week 1-2: **MVP++ (Make it actually usable)**
- [ ] Help command
- [ ] System health check
- [ ] Onboarding flow
- [ ] Settings menu (basic)
- [ ] Better error messages
- [ ] Diagnostic shortcuts (test mic/speaker/ollama)
- **Release:** v0.2-alpha - "Bắt đầu được dùng"

### Week 3-4: **UX Polish**
- [ ] Conversation history
- [ ] Voice optimization
- [ ] Spotify OAuth (if time)
- [ ] Session memory
- [ ] Shortcut commands
- [ ] Retry logic
- **Release:** v0.3-beta - "Dùng được hằng ngày"

### Week 5+: **Expansion**
- [ ] Multi-language
- [ ] Personality modes
- [ ] Daily briefing
- [ ] Desktop GUI
- **Release:** v0.5-rc - "Ready for personal use"

---

## Success Metrics

### Usability (Ba muốn)
- ✅ **Time to first use:** < 5 minutes (after setup)
- ✅ **Error recovery:** User biết cách fix 95% lỗi phổ biến
- ✅ **Feature discoverability:** User tìm được lệnh mới trong 1 phút

### Reliability (Bạn muốn)
- ✅ **Voice recognition accuracy:** > 85% với Vietnamese accent
- ✅ **Response time:** < 2s cho chat, < 1s cho command
- ✅ **Uptime:** > 99% (local, không external)

### Performance
- ✅ **Memory:** < 200MB khi idle
- ✅ **Startup:** < 3s from cold
- ✅ **Battery (laptop):** no significant drain

### User Satisfaction
- ✅ **NPS:** target > 70 (từ Bách + friends)
- ✅ **Feature usage:** > 50% user dùng ≥ 3 features regularly

---

## Implementation Strategy

### Phase 1: Foundation (Week 1-2)
**Owner:** Mình (Dev + BA)
1. Viết acceptance criteria chi tiết cho mỗi feature
2. Tạo test cases (unit + integration)
3. Code từng feature incrementally
4. QA hằng ngày
5. Demo cho Bách cuối tuần

### Phase 2: Polish (Week 3-4)
**Owner:** Mình + feedback từ Bách
1. Collect feedback từ Bách dùng v0.2
2. Fix top issues, prioritize by impact
3. Add refinements

### Phase 3: Release (Week 5+)
**Owner:** Mình
1. Full testing
2. Documentation (README, user guide)
3. Release v0.5-rc

---

## Risks & Mitigation

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Ollama too slow (model large) | High | Pre-warn user, suggest smaller model in onboarding |
| Whisper not accurate enough | High | Voice optimization + retry logic, test before release |
| Spotify auth complex | Medium | Fallback to URL search if OAuth fails |
| Too many features dilute focus | Medium | Stick to MoSCoW, say "no" to W2 scope creep |
| User gets confused by errors | Medium | Standardize error messages, add gợi ý fix |

---

## Q&A with Bách (Product Owner)

**Q: Bạn sẽ dùng app này hằng ngày?**  
A: Đặt ra mục tiêu: v0.2 dùng được, v0.3 dùng hằng ngày

**Q: Priority: chat vs music vs weather?**  
A: Chat > Music > Weather (core > convenience)

**Q: Có cần lưu conversation history?**  
A: Yes, short-term (~10 sessions) để track "tôi hỏi cái gì"

**Q: Spotify là must-have?**  
A: No, local music sufficient for MVP, Spotify is "nice-to-have"

**Q: Multi-language?**  
A: No, Vietnamese only cho MVP, after release có thể add English

**Q: Open source hay private?**  
A: Private for now, open source sau khi stable

---

## Next Step

**Recommendation:** Chúng ta bắt đầu với **Sprint 0 (Week 1-2)** - làm 6 features MUST HAVE.

Nếu bạn đồng ý với analysis này, tôi sẽ:
1. Tạo user stories + acceptance criteria chi tiết
2. Setup testing framework cho features mới
3. Bắt đầu code Week 1 features một cái một cái
4. Demo + feedback hằng ngày

**Có vấn đề gì với analysis này không? Hay nên điều chỉnh scope/priority?**
