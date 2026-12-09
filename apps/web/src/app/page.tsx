import Link from "next/link";
import type { Metadata } from "next";
import { ArrowDown, ArrowUpRight, AudioLines, MessageCircle, Plus, Scale, Users } from "lucide-react";
import { LandingFilm } from "@/components/layout/landing-film";

export const metadata: Metadata = {
  title: "AkademiX10 | Kurumsal Eğitim, Danışmanlık ve Yapay Zekâ ile Prova",
  description: "Kuruma özel liderlik eğitimleri, danışmanlık ve gerçek iş konuşmalarını prova edebileceğiniz AkademX10 eğitim platformu.",
};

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

const trainingAreas = [
  {
    title: "Liderlik ve yönetim",
    topics: ["Yeni nesil liderlik", "Yönetici gelişimi", "Koçluk yaklaşımıyla liderlik", "Değişim liderliği", "Çok kuşaklı ekip yönetimi"],
  },
  {
    title: "İş birliği ve kurum kültürü",
    topics: ["İşin Sahibi Programı", "Geri bildirim kültürü ve zor konuşmalar", "Takımdaşlık ve güven", "Çatışma yönetimi ve müzakere", "Psikolojik güvenlik"],
  },
  {
    title: "Profesyonel gelişim",
    topics: ["Profesyonel Hayata İlk Adım", "Öğrenme çevikliği", "Karar verme ve problem çözme", "Duygusal dayanıklılık ve sürdürülebilir performans"],
  },
  {
    title: "Yapay zekâ çağında insan becerileri",
    topics: ["Eleştirel düşünme ve muhakeme", "İş birliği", "Etik karar verme"],
  },
  {
    title: "Satış ve müşteri deneyimi",
    topics: ["Danışman satış yaklaşımı", "Satışta hikâyeleştirme", "Müşteri deneyimi", "Telefonda iletişim ve satış"],
  },
];

const consultingServices = [
  {
    title: "Bireysel danışmanlık ve mentörlük",
    description: "Kendi gelişimine yatırım yapmak isteyen profesyoneller için kişiye özel programlar ve bire bir mentörlük.",
  },
  {
    title: "Müşteri deneyimi ve operasyon",
    description: "Müşteri hizmetlerinde ekipleri ve iş süreçlerini birlikte ele alan uçtan uca danışmanlık.",
  },
  {
    title: "İşe alım ve işe başlangıç",
    description: "İhtiyaç analizinden aday değerlendirmesine, mülakattan yerleştirmeye uzanan işe alım desteği. İlk işine yerleştirilen adaylar için bir günlük başlangıç eğitimi ve üç saatlik mentörlük desteği.",
  },
];

const trainers = [
  {
    name: "Nilay Ekin",
    expertise: "Müşteri deneyimi ve ekip gelişimi",
    bio: "Hacettepe Üniversitesi Psikoloji Bölümü mezunu. Yaratıcı drama ve tiyatro deneyimini, 25 yılı aşkın kurumsal kariyerinde edindiği ekip yönetimi, satış operasyonları ve çalışan gelişimi tecrübesiyle birleştiriyor.",
  },
  {
    name: "Derya Yılmaz Ökmen",
    expertise: "Liderlik, operasyon ve koçluk",
    bio: "İstanbul Üniversitesi Jeofizik Mühendisliği Bölümü mezunu. Kurumsal kariyeri 25 yılı aşıyor. Yöneticilik deneyimini ve International Coaching Academy’de aldığı profesyonel koçluk eğitimini liderlik ve kurumsal dönüşüm çalışmalarına taşıyor.",
  },
];

export default function HomePage() {
  return (
    <main id="baslangic" className="film-home" lang="tr">
      <header className="film-nav">
        <a href="#baslangic" className="signal-brand"><AudioLines aria-hidden="true" /> AkademX10</a>
        <nav aria-label="Site menüsü">
          <a href="#deneyim" className="film-nav-intro">Deneyim</a>
          <a href="#egitimler" className="film-nav-programs">Eğitimler</a>
          <a href="#hakkimizda" className="film-nav-intro">Hakkımızda</a>
          <a href="#iletisim" className="film-nav-contact">İletişim</a>
          <Link href="/login" className="film-login">Giriş yap <ArrowUpRight size={17} aria-hidden="true" /></Link>
        </nav>
      </header>

      <div className="film-sequence">
        <LandingFilm />
        <div className="film-script">
          <section className="film-opening" aria-labelledby="film-title">
            <p className="film-eyebrow">AkademiX10 · Yapay zekâ ile iş hayatı provası</p>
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

      <section id="egitimler" className="film-programs film-content" aria-labelledby="film-programs-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">AkademiX10 Eğitim Danışmanlık</p>
          <h2 id="film-programs-title">Ekibinize özel eğitimler.</h2>
          <p>Yöneticiler, satış ekipleri ve iş hayatına yeni başlayan çalışanlar için kurumunuzun gelişim hedeflerine göre programlar tasarlıyoruz.</p>
          <a className="film-text-link" href="#iletisim">Eğitim ihtiyaçlarınızı konuşalım <ArrowUpRight size={17} aria-hidden="true" /></a>
        </header>
        <div className="film-program-list">
          {trainingAreas.map(({ title, topics }) => (
            <details key={title} name="egitim-alanlari">
              <summary>{title}<Plus size={22} strokeWidth={1.5} aria-hidden="true" /></summary>
              <ul>
                {topics.map((topic) => <li key={topic}>{topic}</li>)}
              </ul>
            </details>
          ))}
        </div>
      </section>

      <section className="film-teams film-content" aria-labelledby="film-services-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">Danışmanlık ve mentörlük</p>
          <h2 id="film-services-title">Gelişimi işe taşıyın.</h2>
        </header>
        <dl>
          {consultingServices.map(({ title, description }) => (
            <div key={title}><dt>{title}</dt><dd>{description}</dd></div>
          ))}
        </dl>
      </section>

      <section id="hakkimizda" className="film-company film-content" aria-labelledby="film-company-title">
        <header className="film-section-heading">
          <p className="film-eyebrow">Hakkımızda</p>
          <h2 id="film-company-title">Sahadan gelen deneyim.</h2>
          <p>AkademiX10’u, 25 yılı aşkın kurumsal deneyime sahip, ekip yönetmiş ve dönüşüm süreçlerine liderlik etmiş profesyoneller kurdu. Yönetim tecrübemizi uygulamalı eğitime taşıyor, kurumlara günlük işte karşılığı olan davranışlar kazandırmaya odaklanıyoruz.</p>
          <a className="film-text-link" href="https://www.youtube.com/watch?v=Kf9rVTf7wY0">Tanıtım videosu <ArrowUpRight size={17} aria-hidden="true" /></a>
        </header>
        <div className="film-trainers">
          <h3>Eğitmenlerimiz</h3>
          {trainers.map(({ name, expertise, bio }) => (
            <article key={name}>
              <p className="film-eyebrow">{expertise}</p>
              <h4>{name}</h4>
              <p>{bio}</p>
            </article>
          ))}
        </div>
        <aside className="film-initiative" aria-labelledby="film-initiative-title">
          <h3 id="film-initiative-title">Girişimcileri destekliyoruz.</h3>
          <p>Sosyal sorumluluk çalışmalarımız kapsamında büyüme yolculuğunun başındaki girişimcilerle liderlik, ekip gelişimi ve kurumsallaşma deneyimimizi paylaşıyoruz.</p>
        </aside>
      </section>

      <section id="iletisim" className="film-invite film-content" aria-labelledby="film-invite-title">
        <h2 id="film-invite-title">Ekibiniz için<br /> <em>birlikte planlayalım.</em></h2>
        <p>AkademiX10 Eğitim Danışmanlık · Ataşehir, İstanbul</p>
        <div className="film-contact-links">
          <a className="film-login" href="mailto:info@akademix10.com">E-posta gönder <ArrowUpRight size={17} aria-hidden="true" /></a>
          <a className="film-text-link" href="tel:+905396590223">0539 659 02 23</a>
          <a className="film-text-link" href="https://wa.me/905396590223">WhatsApp <ArrowUpRight size={17} aria-hidden="true" /></a>
        </div>
        <div className="film-workspace">
          <p>Size atanmış bir eğitim mi var?</p>
          <Link href="/login" className="film-text-link">Çalışma alanına gir <ArrowUpRight size={17} aria-hidden="true" /></Link>
        </div>
      </section>

      <footer className="film-footer">
        <a href="#baslangic" className="signal-brand"><AudioLines aria-hidden="true" /> AkademX10</a>
        <nav aria-label="Alt menü">
          <a href="#kullanim">Örnek konuşmalar</a>
          <a href="#egitimler">Eğitimler</a>
          <a href="#hakkimizda">Hakkımızda</a>
          <a href="#iletisim">İletişim</a>
        </nav>
      </footer>
    </main>
  );
}
