import Link from "next/link";
import { ArrowDown, ArrowUpRight, AudioLines, MessageCircle, Scale, Users } from "lucide-react";
import { LandingFilm } from "@/components/layout/landing-film";

const conversationExamples = [
  {
    title: "Geri bildirim vermek",
    situation: "Bir ekip arkadaşın toplantılarda başkalarının sözünü kesiyor.",
    question: "Davranışın etkisini kişiyi savunmaya itmeden nasıl anlatırsın?",
    Icon: MessageCircle,
  },
  {
    title: "Anlaşmazlığı ele almak",
    situation: "İki ekip aynı teslimat için farklı öncelikler istiyor.",
    question: "İki tarafı dinleyip ortak bir sonraki adımı nasıl belirlersin?",
    Icon: Users,
  },
  {
    title: "Bir kararı açıklamak",
    situation: "Ekip, görev dağılımının adil olmadığını düşünüyor.",
    question: "Kararının dayanağını açıklarken itirazlara nasıl alan açarsın?",
    Icon: Scale,
  },
];

const learningJourney = [
  ["Durumu tanı", "Eğitimdeki kısa videolar ve sorular, konuşmanın bağlamını kurar. Vereceğin kararın kimi etkilediğini düşünürsün."],
  ["Bir yaklaşım dene", "Seçimli bir vakada kararının sonucunu görür, avatarla yapılan açık uçlu provada kendi cümlelerini kurarsın."],
  ["Bir alışkanlık belirle", "Rapordaki geri bildirimden küçük bir davranış seçersin. Örneğin çözüm önermeden önce karşı tarafın ihtiyacını sorarsın."],
];

export default function HomePage() {
  return (
    <main id="baslangic" className="film-home" lang="tr">
      <header className="film-nav">
        <a href="#baslangic" className="signal-brand"><AudioLines aria-hidden="true" /> AkademX10</a>
        <nav aria-label="Site menüsü">
          <a href="#deneyim" className="film-nav-intro">Deneyim</a>
          <a href="#kullanim" className="film-nav-intro">Kullanım alanları</a>
          <Link href="/login" className="film-login">Giriş yap <ArrowUpRight size={17} aria-hidden="true" /></Link>
        </nav>
      </header>

      <div className="film-sequence">
        <LandingFilm />
        <div className="film-script">
          <section className="film-opening" aria-labelledby="film-title">
            <p className="film-eyebrow">Yapay zekâ ile iş hayatı provası</p>
            <h1 id="film-title"><span>Zor konuşmalar</span><em>prova ister.</em></h1>
            <p className="film-lead">Zor geri bildirimleri, ekip içi anlaşmazlıkları ve liderlik kararlarını gerçekçi senaryolarda prova et.</p>
            <a className="film-scroll" href="#gecis" aria-label="Deneyimi keşfet"><ArrowDown size={22} aria-hidden="true" /></a>
          </section>
          <div id="gecis" className="film-passage" aria-hidden="true" />
          <section id="deneyim" className="film-moment film-scenario" aria-labelledby="film-scenario-title">
            <div>
              <p className="film-eyebrow">Senaryo</p>
              <h2 id="film-scenario-title">“Sana söylemeye çekindim.”</h2>
              <p>Ece, gönderilen bir rapordaki hatayı iki saat önce fark etti. Sonunda sana geliyor ve konuşmakta neden geciktiğini açıklıyor. Hem hatayı ele almak hem de bir dahaki sefere daha erken konuşmasını sağlamak istiyorsun. İlk cümlen ne olurdu?</p>
            </div>
          </section>
          <section className="film-moment film-rehearsal" aria-labelledby="film-practice-title">
            <div>
              <p className="film-eyebrow">Canlı prova</p>
              <h2 id="film-practice-title">Sıra sende.</h2>
              <p>Karşındaki kişiyle konuşur gibi yanıt ver. Sistem cevabına karşılık verir ve gerektiğinde bir takip sorusuyla yaklaşımını açmanı ister.</p>
              <blockquote className="film-quote">
                <p>“Bunu bana söylediğin için teşekkür ederim. Önce raporun kimi etkilediğini anlayalım. Sonra bana daha erken gelmeni neyin zorlaştırdığını konuşalım.”</p>
                <footer>Örnek katılımcı yanıtı</footer>
              </blockquote>
            </div>
          </section>
          <section className="film-moment film-insight" aria-labelledby="film-insight-title">
            <div>
              <p className="film-eyebrow">Örnek geri bildirim</p>
              <h2 id="film-insight-title">Tepkinin etkisini fark et.</h2>
              <p>Teşekkür ederek başlamak Ece’nin konuşmasını kolaylaştırıyor. Ardından hatanın etkisini sorman, sorumluluğu konuşmanın içinde tutuyor.</p>
              <p>Bir sonraki provada kapanışı da netleştir. “Bugün raporu birlikte düzeltelim. Yarın kısa bir görüşmeyle bu tür hataları nasıl erken paylaşabileceğimizi konuşalım.”</p>
            </div>
          </section>
        </div>
      </div>

      <section className="film-finale" aria-labelledby="film-feedback-title">
        <p className="film-eyebrow">Kişisel geri bildirim</p>
        <h2 id="film-feedback-title">Her prova, yeni<br />bir <em>bakış açısı.</em></h2>
        <p>Yanıtların eğitim sonunda birlikte değerlendirilir. Raporda hangi davranışlarının işe yaradığını, nerede gelişebileceğini ve bir sonraki görüşmede ne deneyebileceğini görürsün.</p>
      </section>

      <section id="kullanim" className="film-cases film-content" aria-labelledby="film-cases-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">Örnek konuşmalar</p>
          <h2 id="film-cases-title">Hangi konuşmaya hazırlanıyorsun?</h2>
          <p>İş hayatındaki zor anlar farklı. Her birinde söyleyeceğin ilk cümle konuşmanın yönünü değiştirebilir.</p>
        </header>
        <div className="film-case-gallery">
          {conversationExamples.map(({ title, situation, question, Icon }, index) => (
            <article key={title} className="film-case" data-case={index}>
              <Icon size={26} strokeWidth={1.5} aria-hidden="true" />
              <div>
                <h3>{title}</h3>
                <p>{situation}</p>
              </div>
              <p className="film-case-question">{question}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="film-journey film-content" aria-labelledby="film-journey-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">Katılımcı yolculuğu</p>
          <h2 id="film-journey-title">İzle. Dene. Uygula.</h2>
          <p>Bir oturumun sonunda, denediğin yaklaşımın yanında gerçek iş hayatına taşıyabileceğin bir adımın da olur.</p>
        </header>
        <ol>
          {learningJourney.map(([title, description], index) => (
            <li key={title}>
              <span aria-hidden="true">0{index + 1}</span>
              <h3>{title}</h3>
              <p>{description}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="film-teams film-content" aria-labelledby="film-teams-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">Kurumlar için</p>
          <h2 id="film-teams-title">Ekipçe pratik yapın.</h2>
          <p>Ortak bir gelişim hedefi belirleyin. Her katılımcı kendi yanıtını deneyip kişisel geri bildirimini alsın.</p>
        </header>
        <dl>
          <div><dt>Eğitimi hazırlayın</dt><dd>Platform ekibi eğitim akışını, vaka içeriklerini ve değerlendirme ölçütlerini hazırlar.</dd></div>
          <div><dt>Ekibinize atayın</dt><dd>Kurum yöneticileri atanan eğitimleri, katılımcı ilerlemesini ve şirket raporlarını çalışma alanında takip eder.</dd></div>
          <div><dt>Gelişimi konuşun</dt><dd>Katılımcılar güçlü yönlerini ve uygulayacakları bir sonraki adımı kendi gelişim raporlarında görür.</dd></div>
        </dl>
      </section>

      <section className="film-invite film-content" aria-labelledby="film-invite-title">
        <h2 id="film-invite-title">Bir sonraki konuşmana<br /> <em>hazırlan.</em></h2>
        <Link href="/login" className="film-login">Çalışma alanına gir <ArrowUpRight size={19} aria-hidden="true" /></Link>
      </section>
      <footer className="film-footer"><a href="#baslangic" className="signal-brand"><AudioLines aria-hidden="true" /> AkademX10</a><span>Kurumsal öğrenme ve gelişim</span></footer>
    </main>
  );
}
