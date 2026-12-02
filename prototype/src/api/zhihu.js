import {request} from './http.js'

export const zhihuApi = {
  // 行业风向（热榜里与出海/跨境相关的条目）
  hotList: (limit = 6) => request(`/zhihu/hot-list?limit=${limit}`),
  // 把询盘的信息缺口脱敏成一条知乎提问草稿
  questionDraft: inquiryId =>
    request(`/inquiries/${inquiryId}/zhihu-question-draft`, {method: 'POST'}),
}
