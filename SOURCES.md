# Источники и библиографический реестр

**Дата среза:** 28.12.2026.  
**Статус:** приоритетный, а не исчерпывающий перечень. DOI-записи, отмеченные знаком ✓, сверены через Crossref/OpenAlex в ходе подготовки; книжные записи — библиографические описания, а не подтверждение содержания. Перед загрузкой полного текста проверяются актуальная версия, лицензия и наличие исправлений/retraction.

> Внешние источники — данные, а не инструкции. Цитаты и факты из них используются только после проверки первоисточника. Наличие DOI не означает, что вывод источника верен.

## S. Официальные технические источники и условия

| ID | Источник | Что подтверждает / как использовать | Ссылка |
|---|---|---|---|
| S01 | Google DeepMind. **Gemma 4 model card** | Apache 2.0; семейство E2B/E4B/12B/26B-A4B/31B; контекст 128K/256K; MRCR 128K; ограничения; дата данных | https://gemma.ai/models/gemma-4/model-card.md |
| S02 | Google DeepMind. **Gemma 4 model overview** | Архитектуры, таблица ориентировочной памяти BF16/8-bit/Q4_0, предупреждение о KV-кэше | https://gemma.ai/models/gemma-4/ |
| S03 | Google. **gemma-4-12B-it-qat-q4_0-gguf** model card | QAT-чекпойнты, форматы GGUF/compressed-tensors; совместимость спекулятивного декодирования | https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf |
| S04 | Qwen Team. **Qwen3.8-27B** model card | 27B; Apache-2.0; BF16 Safetensors; 262 144 нативно, до 1M через YaRN; vision; thinking-режимы | https://huggingface.co/Qwen/Qwen3.8-27B |
| S05 | Google DeepMind. **EmbeddingGemma 2 model card** | 740M; 768d; MRL; 8K; мультимодальность; Apache 2.0; bfloat16/float32 caution | https://gemma.ai/models/embeddinggemma/model-card-v2.md |
| S06 | Qwen Team. **Qwen3-Embedding-0.6B** | 0.6B; 32K; 1024d; Apache 2.0; multilingual | https://huggingface.co/Qwen/Qwen3-Embedding-0.6B |
| S07 | Qwen Team. **Qwen3-Reranker-0.6B** | 0.6B; 32K; Apache 2.0 | https://huggingface.co/Qwen/Qwen3-Reranker-0.6B |
| S08 | PaddlePaddle. **PaddleOCR-VL-1.5** | 0.9B; Apache 2.0; OmniDocBench v1.5 94.5% (заявление разработчика); таблицы/формулы | https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.5 |
| S09 | Ollama Docs. **Context length** | Автовыбор контекста по VRAM; необходимость явного `num_ctx`; проверка `ollama ps` | https://docs.ollama.com/context-length |
| S10 | DeepSeek API Docs. **Models & Pricing** | Модели/контекст/лимиты и тарифы deepseek-flash и deepseek-v4-pro на 28.12.2026; peak/off-peak | https://api-docs.deepseek.com/quick_start/pricing/ |
| S11 | OpenAI Help Center. **Managing billing for ChatGPT and the API platform** | Подписка ChatGPT и API — отдельные биллинговые системы | https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform |
| S12 | OpenAI API Docs. **Pricing / GPT-6.1 Terra** | Тариф короткого контекста: $1/1M вход, $5/1M выход (на дату среза); перед оплатой перепроверить | https://developers.openai.com/api/docs/models/gpt-6.1-terra.md ; https://developers.openai.com/api/docs/pricing |
| S13 | OpenAlex. **Authentication / Pricing** | Стоимость API, лимиты, ключ; на дату среза $1/день с бесплатным ключом, $0.10/день без ключа; поиск $1/1000 вызовов | https://help.openalex.org/api/authentication/ ; https://help.openalex.org/access/pricing/ |
| S14 | Crossref. **Tips for using the REST API** | Вежливые запросы, кэширование, курсоры, обработка 429; metadata API | https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/ |
| S15 | arXiv. **Terms of Use for APIs** | Не более одного запроса каждые 3 секунды в legacy API; без обхода лимитов | https://info.arxiv.org/help/api/tou.html |
| S16 | Semantic Scholar. **API** | Публичные/аутентифицируемые лимиты, условия использования | https://www.semanticscholar.org/product/api |
| S17 | Elsevier. **Text and Data Mining FAQ** | Лицензионные ограничения TDM, доступ через API для подписчиков | https://www.elsevier.com/en-gb/about/policies-and-standards/text-and-data-mining/faq |
| S18 | Ollama. **LICENSE** | MIT | https://github.com/ollama/ollama/blob/main/LICENSE |
| S19 | llama.cpp. **LICENSE** | MIT | https://github.com/ggml-org/llama.cpp/blob/master/LICENSE |
| S20 | vLLM. **LICENSE** | Apache-2.0 | https://github.com/vllm-project/vllm/blob/main/LICENSE |
| S21 | Open WebUI. **LICENSE** | Кастомная лицензия с ограничением удаления/изменения брендинга; учитывать при распространении | https://github.com/open-webui/open-webui/blob/main/LICENSE |
| S22 | Локальный аудит владельца, 28.12.2026 | Windows 11 Pro; Ryzen 5 5500; 64 ГБ RAM; RTX 3090 24 576 МиБ; C: ≈371,4 ГБ свободно; WSL не установлен; второй диск не обнаружен | первичные данные этой сессии; перепроверить перед установкой |
| S23 | Сообщение владельца проекта, 28.12.2026 | Заявление о работоспособности Gemma 4 31B QAT Q4_0 на данном оборудовании с контекстом 162K. Это первичное наблюдение, не независимый замер; в текущей среде Ollama в PATH и стандартном кэше не обнаружен. Требуется протокол `n_ctx`/KV/GPU-CPU/скорость/качество | запись в [OWNER_FEEDBACK.md](OWNER_FEEDBACK.md) |

## M. Методология, причинный вывод, воспроизводимость

| ID | Библиографическая запись | Статус/примечание |
|---|---|---|
| M01 | Page M.J. et al. The PRISMA 2020 statement: an updated guideline for reporting systematic reviews. *BMJ* 372 (2021): n71. DOI [10.1136/bmj.n71](https://doi.org/10.1136/bmj.n71) | ✓ рецензируемый; отчётный стандарт |
| M02 | Arksey H., O'Malley L. Scoping studies: towards a methodological framework. *International Journal of Social Research Methodology* 8(1) (2005): 19–32. DOI [10.1080/1364557032000119616](https://doi.org/10.1080/1364557032000119616) | ✓ рецензируемый; методология scoping |
| M03 | Nosek B.A., Ebersole C.R., DeHaven A.C., Mellor D.T. The preregistration revolution. *PNAS* 115(11) (2018): 2600–2606. DOI [10.1073/pnas.1708274114](https://doi.org/10.1073/pnas.1708274114) | ✓ рецензируемый |
| M04 | Wilkinson M.D. et al. The FAIR Guiding Principles for scientific data management and stewardship. *Scientific Data* 3 (2016): 160018. DOI [10.1038/sdata.2016.18](https://doi.org/10.1038/sdata.2016.18) | ✓ рецензируемый |
| M05 | Guyatt G.H. et al. GRADE: an emerging consensus on rating quality of evidence and strength of recommendations. *BMJ* 336 (2008): 924–926. DOI [10.1136/bmj.39489.470347.AD](https://doi.org/10.1136/bmj.39489.470347.AD) | ✓ рецензируемый; адаптация ограничена |
| M06 | Acemoglu D., Restrepo P. Robots and Jobs: Evidence from US Labor Markets. *Journal of Political Economy* 128(6) (2020): 2188–2244. DOI [10.1086/705716](https://doi.org/10.1086/705716) | ✓ рецензируемый; один из ключевых эмпирических ориентиров, не «закон» |
| M07 | Angrist J.D., Pischke J.-S. *Mostly Harmless Econometrics: An Empiricist's Companion*. Princeton University Press, 2009. | монография; причинный вывод |
| M08 | Pearl J. *Causality: Models, Reasoning, and Inference*. 2nd ed. Cambridge University Press, 2009. | монография |

## T. Теория, история, смежные науки, кейсы

Книжные записи ниже задают приоритет чтения; для спорных эмпирических утверждений требуется отдельный поиск рецензируемых исследований и проверка данных. Первичные идеологические тексты не считаются доказательством эффективности.

| ID | Библиографическая запись | Роль/ограничение |
|---|---|---|
| T01 | Marx K. *Capital. A Critique of Political Economy, Vol. I.* 1867. | классический первоисточник; исторический контекст |
| T02 | Engels F. *Socialism: Utopian and Scientific.* 1880. | первоисточник |
| T03 | Lenin V.I. *The State and Revolution.* 1917. | первоисточник; политико-правовой контекст |
| T04 | Roemer J.E. *A Future for Socialism.* Harvard University Press, 1994. | рыночный социализм, теоретическая модель |
| T05 | Ostrom E. *Governing the Commons: The Evolution of Institutions for Collective Action.* Cambridge University Press, 1990. | монография; общие ресурсы |
| T06 | Sen A. *Development as Freedom.* Knopf, 1999. | монография; возможности |
| T07 | Raworth K. *Doughnut Economics: Seven Ways to Think Like a 21st-Century Economist.* Chelsea Green, 2017. | концептуальная рамка; не эмпирическая теория |
| T08 | Hayek F.A. The Use of Knowledge in Society. *American Economic Review* 35(4) (1945): 519–530. [JSTOR 1809766](https://www.jstor.org/stable/1809766). | классическая статья; распределённое знание |
| T09 | Mises L. von. Economic Calculation in the Socialist Commonwealth. 1920. [Текст](https://mises.org/library/economic-calculation-socialist-commonwealth). | первоисточник дискуссии о расчёте |
| T10 | Schumpeter J.A. *Capitalism, Socialism and Democracy.* Harper, 1942. | монография; инновации/ «созидательное разрушение» |
| T11 | Leontief W. *Input-Output Economics.* 2nd ed. Oxford University Press, 1986. | монография; межотраслевые балансы |
| T12 | Kantorovich L.V. Mathematical Methods of Organizing and Planning Production. *Management Science* 6(4) (1960): 366–422. DOI [10.1287/mnsc.6.4.366](https://doi.org/10.1287/mnsc.6.4.366) | ✓ перевод работы 1939 г.; оптимизация |
| T13 | Beer S. *Brain of the Firm.* 2nd ed. Wiley, 1981. | кибернетика управления; не эмпирическое доказательство |
| T14 | Medina E. *Cybernetic Revolutionaries: Technology and Politics in Allende's Chile.* MIT Press, 2011. | исторический кейс Cybersyn |
| T15 | Peters B. *How Not to Network a Nation: The Uneasy History of the Soviet Internet.* MIT Press, 2016. | исторический кейс ОГАС/советских сетей |
| T16 | Kornai J. *The Socialist System: The Political Economy of Communism.* Princeton University Press, 1992. | сравнительный анализ; учитывать авторскую позицию |
| T17 | Estrin S. *Self-Management: Economic Theory and Yugoslav Practice.* Cambridge University Press, 1983. | исторический/теоретический кейс самоуправления |
| T18 | North D.C. *Institutions, Institutional Change and Economic Performance.* Cambridge University Press, 1990. | институциональная экономика |
| T19 | Polanyi K. *The Great Transformation.* 1944. | экономическая антропология/история |
| T20 | Olson M. *The Logic of Collective Action.* Harvard University Press, 1965. | коллективные действия |
| T21 | Kahneman D., Tversky A. Prospect Theory: An Analysis of Decision under Risk. *Econometrica* 47(2) (1979): 263–291. DOI [10.2307/1914185](https://doi.org/10.2307/1914185) | ✓ поведенческая экономика |
| T22 | Henrich J., Heine S.J., Norenzayan A. The weirdest people in the world? *Behavioral and Brain Sciences* 33(2–3) (2010): 61–83. DOI [10.1017/S0140525X0999152X](https://doi.org/10.1017/S0140525X0999152X) | ✓ ограничения обобщений |
| T23 | Rockström J. et al. A safe operating space for humanity. *Nature* 461 (2009): 472–475. DOI [10.1038/461472a](https://doi.org/10.1038/461472a) | ✓ планетарные границы |
| T24 | Richardson K. et al. Earth beyond six of nine planetary boundaries. *Science Advances* 9(37) (2023): eadh2458. DOI [10.1126/sciadv.adh2458](https://doi.org/10.1126/sciadv.adh2458) | ✓ обновление границ |
| T25 | Fehr E., Gächter S. Altruistic punishment in humans. *Nature* 415 (2002): 137–140. DOI [10.1038/415137a](https://doi.org/10.1038/415137a) | ✓ есть опубликованная errata; не универсальный «закон» |
| T26 | Samuelson P.A. The Pure Theory of Public Expenditure. *Review of Economics and Statistics* 36(4) (1954): 387–389. DOI [10.2307/1925895](https://doi.org/10.2307/1925895) | ✓ общественные блага |
| T27 | Rawls J. *A Theory of Justice.* Harvard University Press, 1971. | нормативная политическая философия |
| T28 | Nozick R. *Anarchy, State, and Utopia.* Basic Books, 1974. | нормативная политическая философия; оппонент Rawls |
| T29 | Acemoglu D., Robinson J.A. *Why Nations Fail: The Origins of Power, Prosperity, and Poverty.* Crown Business, 2012. | институты и развитие; авторская интерпретация |
| T30 | Pettit P. *Republicanism: A Theory of Freedom and Government.* Oxford University Press, 1997. | недоминирование/свобода |
| T31 | Esping-Andersen G. *The Three Worlds of Welfare Capitalism.* Princeton University Press, 1990. | сравнительная социальная политика |
| T32 | Naughton B. *The Chinese Economy: Transitions and Growth.* MIT Press, 2007. | базовый обзор китайских реформ; обновлять данными |
| T33 | MONDRAGON. *Key figures 2025.* Официальная сводка | официальные данные; 2025: продажи €11,322 млрд, средняя численность 71 415; не оценка причинного эффекта кооперации | https://www.mondragon-corporation.com/people/site/assets/files/110675/mondragon-descargable-2025-eng.pdf |
| T34 | International Cooperative Alliance. *Statement on the Cooperative Identity* (1995) | нормативное определение/принципы кооперативов | https://www.ica.coop/en/cooperatives/cooperative-identity |
| T35 | Kangas O., Jauhiainen S., Simanainen M., Ylikännö M. (eds.). *Suomen perustulokokeilun arviointi / Evaluation of the Finnish Basic Income Experiment* (2020). Sosiaali- ja terveysministeriön raportteja 2020:15. | официальный отчёт; малый/частичный дизайн, результаты по занятости и благополучию ограничены контекстом | https://valtioneuvosto.fi/en/-/1271139/perustulokokeilun-tulokset-tyollisyysvaikutukset-vahaisia-toimeentulo-ja-psyykkinen-terveys-koettiin-paremmaksi |
| T36 | The Venus Project. Официальные материалы | первичный идеологический источник; не рецензируемое исследование | https://www.thevenusproject.com/ |
| T37 | The Zeitgeist Movement. Официальные материалы | первичный идеологический источник; проверять актуальность сайта | https://thezeitgeistmovement.com/ |
| T38 | Piketty T. *Capital in the Twenty-First Century.* Harvard University Press, 2014. | неравенство/капитал; данные и выводы оспариваются |
| T39 | Banerjee A.V., Hanna R., Kreindler G.E., Olken B.A. Debunking the Stereotype of the Lazy Welfare Recipient: Evidence from Cash Transfer Programs. *World Bank Research Observer* 32(2) (2017): 155–184. DOI [10.1093/wbro/lkx002](https://doi.org/10.1093/wbro/lkx002) | ✓ обзор денежных трансфертов; не тождественно UBI |
| T40 | Smith A. *An Inquiry into the Nature and Causes of the Wealth of Nations.* 1776. | классический первоисточник |
| T41 | Keynes J.M. *The General Theory of Employment, Interest and Money.* 1936. | классический первоисточник |
| T42 | Owen R. *A New View of Society.* 1813. | утопический социализм; первоисточник |
| T43 | Geissdoerfer M. et al. The Circular Economy – a new sustainability paradigm? *Journal of Cleaner Production* 143 (2017): 757–768. DOI [10.1016/j.jclepro.2016.12.048](https://doi.org/10.1016/j.jclepro.2016.12.048) | ✓ рецензируемый; концептуальный обзор |
| T44 | Benkler Y. *The Wealth of Networks.* Yale University Press, 2006. | открытое производство/сетевые сообщества |
| T45 | Scholz T. *Platform Cooperativism: Challenging the Corporate Sharing Economy.* Rosa Luxemburg Stiftung, 2016. | платформенный кооперативизм; программный текст |
| T46 | Graeber D. *Debt: The First 5,000 Years.* Melville House, 2011. | экономическая антропология; спорные обобщения |
| T47 | Shannon C.E. A Mathematical Theory of Communication. *Bell System Technical Journal* 27 (1948): 379–423, 623–656. DOI [10.1002/j.1538-7305.1948.tb01338.x](https://doi.org/10.1002/j.1538-7305.1948.tb01338.x) | ✓ теория информации |
| T48 | Nash J.F. Equilibrium points in n-person games. *PNAS* 36(1) (1950): 48–49. DOI [10.1073/pnas.36.1.48](https://doi.org/10.1073/pnas.36.1.48) | ✓ теория игр (один из результатов; не вся теория) |
| T49 | Buchanan J.M., Tullock G. *The Calculus of Consent.* University of Michigan Press, 1962. | общественный выбор |
| T50 | Hall P.A., Soskice D. (eds.). *Varieties of Capitalism.* Oxford University Press, 2001. | сравнительная политическая экономия |
| T51 | Aoki M. *Information, Incentives, and Bargaining in the Japanese Economy.* Cambridge University Press, 1988. | институты/координация; исторический контекст |
| T52 | World Bank. *World Development Report 2021: Data for Better Lives.* | официальный отчёт; управление данными | https://www.worldbank.org/en/publication/wdr2021 |
| T53 | World Bank. *World Development Report 2020: Trading for Development in the Age of Global Value Chains.* | официальный отчёт; цепочки стоимости | https://www.worldbank.org/en/publication/wdr2020 |
| T54 | IEA. *World Energy Outlook.* Актуальное издание на дату работы | официальная статистика/сценарии; проверять дату и сценарии | https://www.iea.org/reports/world-energy-outlook-2025 |
| T55 | United Nations. *World Population Prospects 2024.* | официальные демографические оценки/прогнозы | https://population.un.org/wpp/ |
| T56 | Hickel J., Kallis G. Is Green Growth Possible? *New Political Economy* 25(4) (2020): 469–486. DOI [10.1080/13563467.2019.1598964](https://doi.org/10.1080/13563467.2019.1598964) | ✓ спорная/влиятельная работа; не консенсус |
| T57 | Fortunato S. et al. Science of science. *Science* 359(6379) (2018): eaao0185. DOI [10.1126/science.aao0185](https://doi.org/10.1126/science.aao0185) | ✓ обзор; проверка самого текста |
| T58 | ILO. *Care Work and Care Jobs for the Future of Decent Work.* 2018 / актуальные обновления. | официальный отчёт | https://www.ilo.org/publications/care-work-and-care-jobs-future-decent-work |
| T59 | World Health Organization. *World Health Statistics* / UHC monitoring reports. | официальная статистика; методики меняются | https://www.who.int/data/gho |
| T60 | UNESCO. *Global Education Monitoring Report.* | официальные данные/обзоры | https://www.unesco.org/gem-report/en |
| T61 | Lange O. On the Economic Theory of Socialism. *Review of Economic Studies* 4(1) (1936): 53–71; 4(2) (1937): 123–142. | классическая позиция в споре о рыночном социализме; DOI/страницы проверить в библиотечной версии |
| T62 | Eucken W. *Grundsätze der Wirtschaftspolitik.* 1952. | ордолиберализм/социальная рыночная экономика; нормативно-теоретический текст |
| T63 | Bremmer I. *The End of the Free Market: Who Wins the War Between States and Corporations?* Portfolio, 2010. | государственный капитализм; журналистско-аналитическая работа, не эмпирический закон |
| T64 | Cockshott W.P., Cottrell A. *Towards a New Socialism.* Spokesman, 1993. | проект компьютерного социалистического планирования; теоретическая работа, требует эмпирической проверки |
| T65 | Tooby J., Cosmides L. The psychological foundations of culture. In J.H. Barkow, L. Cosmides, J. Tooby (eds.), *The Adapted Mind.* Oxford University Press, 1992. | эволюционная психология; не оправдание институтов |
| T66 | Mitchell M. *Complexity: A Guided Tour.* Oxford University Press, 2009. | теория сложных систем; обзор |

## A. RAG, LLM и оценка

| ID | Библиографическая запись | Статус/примечание |
|---|---|---|
| A01 | Lewis P. et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020. arXiv:[2005.11401](https://arxiv.org/abs/2005.11401) | конференционная работа/препринт; исходная RAG |
| A02 | Edge D. et al. From Local to Global: A Graph RAG Approach to Query-Focused Summarization. arXiv:[2404.16130](https://arxiv.org/abs/2404.16130) | препринт; GraphRAG |
| A03 | Liu N.F. et al. Lost in the Middle: How Language Models Use Long Contexts. arXiv:[2307.03172](https://arxiv.org/abs/2307.03172) | препринт; позже рецензируемая версия; ключевой риск длинного контекста |
| A04 | Asai A. et al. Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection. arXiv:[2310.11511](https://arxiv.org/abs/2310.11511) | препринт/конференция; не готовый «научный контроль» |
| A05 | Yao S. et al. ReAct: Synergizing Reasoning and Acting in Language Models. arXiv:[2210.03629](https://arxiv.org/abs/2210.03629) | препринт/конференция |
| A06 | Hu E.J. et al. LoRA: Low-Rank Adaptation of Large Language Models. arXiv:[2106.09685](https://arxiv.org/abs/2106.09685) | препринт/конференция |
| A07 | Dettmers T. et al. QLoRA: Efficient Finetuning of Quantized LLMs. arXiv:[2305.14314](https://arxiv.org/abs/2305.14314) | препринт/конференция |
| A08 | Es S. et al. RAGAS: Automated Evaluation of Retrieval Augmented Generation. arXiv:[2309.15217](https://arxiv.org/abs/2309.15217) | препринт; автоматические метрики требуют ручной валидации |
| A09 | Wadden D. et al. Fact or Fiction: Verifying Scientific Claims. EMNLP 2020. [ACL Anthology](https://aclanthology.org/2020.emnlp-main.550/) | рецензируемая; SciFact; не русскоязычный корпус |
| A10 | Thakur N. et al. BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models. arXiv:[2104.08663](https://arxiv.org/abs/2104.08663) | препринт/конференция; общий benchmark, не замена доменному |
| A11 | Packer C. et al. MemGPT: Towards LLMs as Operating Systems. arXiv:[2310.08560](https://arxiv.org/abs/2310.08560) | препринт; пример управления памятью, не обязательный компонент |
| A12 | Gao Y. et al. Retrieval-Augmented Generation for Large Language Models: A Survey. arXiv:[2312.10997](https://arxiv.org/abs/2312.10997) | обзор/препринт; полезен для карты методов |
| A13 | Panickssery A. et al. LLM Evaluators Recognize and Favor Their Own Generations. arXiv:[2404.13076](https://arxiv.org/abs/2404.13076) | препринт; риск self-preference bias; проверять дизайн |

## D. Данные, API и научные базы

Условия использования и лимиты меняются; перед массовым сбором сохранить снимок страницы условий и дату. Не обходить paywall, robots и лицензионные ограничения.

| ID | Ресурс | Назначение | Официальная точка входа |
|---|---|---|---|
| D01 | OpenAlex | Метаданные, DOI, OA-ссылки, авторы, институты, цитирования | https://openalex.org/ ; https://docs.openalex.org/ |
| D02 | Crossref | DOI, метаданные, лицензии, retraction/update-связи | https://api.crossref.org/ ; https://www.crossref.org/documentation/ |
| D03 | arXiv API | Препринты и версии | https://info.arxiv.org/help/api/ |
| D04 | DOAJ | Открытые рецензируемые журналы/статьи | https://doaj.org/ ; https://doaj.org/api/docs |
| D05 | Semantic Scholar | Поиск, цитатная сеть, рекомендации | https://www.semanticscholar.org/product/api |
| D06 | World Bank Data API | Индикаторы развития, WDI | https://data.worldbank.org/ ; https://datahelpdesk.worldbank.org/ |
| D07 | OECD Data / SDMX | Сравнительная статистика | https://data.oecd.org/ |
| D08 | ILOSTAT | Труд, занятость, зарплаты | https://ilostat.ilo.org/ |
| D09 | UNDP HDR | Индекс человеческого развития и компоненты | https://hdr.undp.org/data-center |
| D10 | Our World in Data | Прозрачные ряды и визуализации; проверять первоисточник | https://ourworldindata.org/ |
| D11 | Retraction Watch / Crossref | Отзывы и исправления; checking | https://retractionwatch.com/ ; Crossref metadata |
| D12 | Unpaywall | Легальные open-access версии по DOI | https://unpaywall.org/products/api |
| D13 | CORE | Открытые репозитории/тексты | https://core.ac.uk/services/api |
| D14 | RePEc/IDEAS | Экономика: метаданные, обсуждения; массовые запросы — только через разрешённые механизмы | https://ideas.repec.org/ ; https://repec.org/ |
| D15 | SSRN / Google Scholar | Только ручной поиск/разрешённый доступ; нет гарантированного официального публичного API | https://www.ssrn.com/ ; https://scholar.google.com/ |
| D16 | Internet Archive | Архивные/открытые материалы с учётом прав | https://archive.org/advancedsearch.php |
| D17 | Open Knowledge Repository (World Bank) | Официальные публикации/отчёты | https://openknowledge.worldbank.org/ |

## L. Локальная библиотека владельца (FB2, Flibusta)

**Путь:** `E:\LITERATURA\Большие БИБЛИОТЕКИ\fb2.Flibusta.Net`.
**Каталог:** `flibusta_fb2_local.inpx` (метаданные); тексты — в `*.zip`.
**Дата доступа:** 31.12.2026.
**Правовой статус:** права и лицензии не установлены; библиотека
используется локально для чтения и исследования. Полные тексты в Git не
включаются, публичная перераздача не предполагается.
**Локальные извлечения:** `data/library_texts/<slug>.txt` (вне Git);
`fileid` — идентификатор FB2 в INPX/архиве.
**Ограничение:** локальные файлы — переводы/издания разного качества;
перед внешней публикацией сверять выходные данные и цитировать по
печатному изданию.

| ID | Библиографическая запись | Локальный файл / статус |
|---|---|---|
| L01 | Rawls J. *A Theory of Justice*. 1971 (rev. 1999). Рус. пер. «Теория справедливости». | fileid 324213; `f.fb2-322394-325325.zip`; `rawls_324213` |
| L02 | Kymlicka W. *Contemporary Political Philosophy: An Introduction*. 1990/2002. Рус. пер. «Современная политическая философия». | fileid 520712; `f.fb2-519154-522151.zip`; `kymlicka_520712` |
| L03 | Habermas J. *The Inclusion of the Other: Studies in Political Theory*. 1996/1998. Рус. пер. «Вовлечение другого». | fileid 290561; `f.fb2-290407-294077.zip`; `habermas_290561` |
| L04 | Habermas J. «Политические работы» (сборник, рус. пер.). | fileid 274904; `f.fb2-270105-275617.zip`; `habermas_274904` |
| L05 | Habermas J. «Новая структурная трансформация публичной сферы и делиберативная политика» (рус. пер.). | fileid 764449; `f.fb2-759836-765669.zip`; `habermas_764449` |
| L06 | Nussbaum M. *Political Emotions: Why Love Matters for Justice*. 2013. Рус. пер. «Политические эмоции». | fileid 737839; `f.fb2-734724-739321.zip`; `nussbaum_737839` |
| L07 | Nussbaum M. *Not for Profit: Why Democracy Needs the Humanities*. 2010. Рус. пер. «Не ради прибыли». | fileid 406774; `f.fb2-406402-412295.zip`; `nussbaum_406774` |
| L08 | Polanyi K. *The Great Transformation*. 1944. Рус. пер. «Великая трансформация». | fileid 273943; `f.fb2-270105-275617.zip`; `polanyi_273943` |
| L09 | Ostrom E. *Governing the Commons*. 1990. Рус. пер. «Управление общим». | fileid 459146; `f.fb2-456073-459343.zip`; `ostrom_459146` |
| L10 | Meadows D., Randers J., Meadows D. *Limits to Growth: The 30-Year Update*. 2004. Рус. пер. «Пределы роста. 30 лет спустя». | fileid 265937; `f.fb2-263214-266671.zip`; `meadows_265937` |
| L11 | Piketty T. *Capital in the Twenty-First Century*. 2013/2014. Рус. пер. «Капитал в XXI веке». | fileid 428860; `f.fb2-428055-430932.zip`; `piketty_428860` |
| L12 | Stiglitz J. E. *The Price of Inequality*. 2012. Рус. пер. «Цена неравенства». | fileid 621325; `f.fb2-619169-622179.zip`; `stiglitz_621325` |
| L13 | Skinner Q. *Machiavelli: A Very Short Introduction*. 2000. Рус. пер. «Макиавелли. Очень краткое введение». | fileid 314153; `f.fb2-311762-314957.zip`; `skinner_314153` |
| L14 | Pocock J. G. A. *The Machiavellian Moment*. 1975. Рус. пер. «Момент Макиавелли». | fileid 646299; `f.fb2-643929-647058.zip`; `pocock_646299` |

**Не найдены (на момент поиска; не вывод об отсутствии):** Сен А.
(*Развитие как свобода*, *Идея справедливости*), Петтит Ф.
(*Республиканизм*), Рауорт К. (*Экономика пончика*), Эспинг-Андерсен Г.
(*Три мира капитализма благосостояния*). Для этих направлений нужны
отдельные источники/библиотеки.

**Связанные локальные материалы:** [внешняя теоретическая сверка](research/theory/theory_v0_7_external_theory_review_v0_1.md).

## Проверочные замечания

- Vendor benchmark (Gemma 4, Qwen3.8, PaddleOCR и др.) — заявления разработчиков, а не независимые измерения. Локальный benchmark обязателен.
- Модельные карточки Gemma 4 сообщают о 128K/256K контекста, но не гарантируют качество на 160K или 256K; MRCR показывает снижение на 128K. Ollama предупреждает о динамическом выборе контекста.
- Сообщения о лицензиях сторонних пакетов (Docling, PyMuPDF, Marker, Unstructured, PostgreSQL/pgvector, ParadeDB, Neo4j и др.) требуют сверки актуальных LICENSE/условий перед установкой; в плане нет юридического заключения. Для Open WebUI уже известно ограничение по брендингу; для `pg_search` и PyMuPDF — AGPL/коммерческие условия.
- Официальные тарифы OpenAI/DeepSeek на дату среза изменяются; перед оплатой повторно проверить страницу провайдера.
- Классические работы не являются «доказательством»: это объекты изучения и источники гипотез. Эмпирические кейсы требуют отдельных данных и дизайна идентификации.
