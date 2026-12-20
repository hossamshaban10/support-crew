# نتائج RAG

- الحالات: 70 (51 لها إجابة)
- العتبة الحالية: 0.45 → precision 0.94, recall 0.922, F1 0.931, hit@1 42/47

| threshold | precision | recall | F1 | hit@1 |
|---|---|---|---|---|
| 0.25 | 0.82 | 0.98 | 0.893 | 42/50 |
| 0.3 | 0.862 | 0.98 | 0.917 | 42/50 |
| 0.35 | 0.893 | 0.98 | 0.935 | 42/50 |
| 0.4 | 0.893 | 0.98 | 0.935 | 42/50 |
| 0.45 | 0.94 | 0.922 | 0.931 | 42/47 |
| 0.5 | 0.956 | 0.843 | 0.896 | 39/43 |
| 0.55 | 0.951 | 0.765 | 0.848 | 35/39 |
| 0.6 | 0.951 | 0.765 | 0.848 | 35/39 |
| 0.65 | 0.949 | 0.725 | 0.822 | 34/37 |

أفضل عتبة على البيانات دي: **0.35** (F1 0.935)

## أخطاء الاسترجاع عند العتبة الحالية

- `بتشحنوا مع مين` score=0.4459 متوقع=shipping:61 طلع=shipping:67 (pred=False, truth=True)
- `مدة الإرجاع كام` score=0.8848 متوقع=returns:44 طلع=returns:52 (pred=True, truth=True)
- `إيه اللي مبيترجعش` score=0.4266 متوقع=returns:46 طلع=returns:53 (pred=False, truth=True)
- `الفلوس بترجع إمتى` score=0.8406 متوقع=returns:47 طلع=cancellation:15 (pred=True, truth=True)
- `أرجع بعد المدة` score=0.8272 متوقع=returns:52 طلع=returns:44 (pred=True, truth=True)
- `أرجع جزء من الأوردر` score=0.642 متوقع=returns:53 طلع=cancellation:16 (pred=True, truth=True)
- `طرق الدفع المتاحة` score=0.4991 متوقع=payment:18 طلع=payment:21 (pred=True, truth=True)
- `ينفع أجمع عرضين` score=0.0566 متوقع=promotions:38 طلع=warranty:79 (pred=False, truth=True)
- `أعدل الأوردر` score=0.4151 متوقع=cancellation:12 طلع=shipping:64 (pred=False, truth=True)
- `بتعملوا توصيل في نفس اليوم` score=0.4829 متوقع=None طلع=shipping:56 (pred=True, truth=False)
- `اللون المتاح إيه` score=0.8393 متوقع=None طلع=returns:49 (pred=True, truth=False)
- `بتقبلوا دفع عند الاستلام في السودان` score=0.6828 متوقع=None طلع=payment:21 (pred=True, truth=False)
