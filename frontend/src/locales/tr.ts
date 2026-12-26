// Every text the user sees. Another language is another file with this shape.
export const tr = {
  appName: 'Beni Ne Kurtarır?',
  write: {
    title: 'Bugün nasılsın?',
    subtitle: 'Filtresiz yaz. Doğru kelimeleri aramana gerek yok.',
    label: 'Nasıl hissediyorsun?',
    placeholder: 'Bugün…',
    submit: 'Anlat',
    loading: 'Yazdıkların okunuyor…',
    notice:
      'Bu bir terapi uygulaması değildir. Yazdığın metin analiz için bir yapay zekâ servisine gönderilir. Biz kaydetmiyoruz.',
  },
  questions: {
    direction: 'Bu duyguda kalmak mı istiyorsun, içinden çıkmak mı?',
    directions: { stay: 'Biraz kalayım', leave: 'Çıkmak istiyorum' },
    time: 'Ne kadar vaktin var?',
    times: { short: 'Kısa', medium: '1-2 saat', evening: 'Bütün akşam' },
    submit: 'Önerileri göster',
    loading: 'Sana göre bir şeyler seçiliyor…',
  },
  results: {
    title: 'Bunlar iyi gelebilir',
    categories: { film: 'İzle', music: 'Dinle' },
    kinds: { movie: 'Film', tv: 'Dizi' },
    emptyCategory: 'Burada şu an uygun bir şey bulamadık.',
    openTmdb: "TMDB'de aç",
    openDeezer: "Deezer'da aç",
    play: 'Dinle',
    player: 'Deezer oynatıcısı',
    noneLeft: 'Burada gösterecek başka uygun bir şey kalmadı.',
    more: 'Başka öneriler',
    loadingMore: 'Başka bir şeyler aranıyor…',
    changeAnswers: 'Cevapları değiştir',
  },
  support: {
    title: 'Bunu yazman önemli.',
    message:
      'Şu an zor bir yerden geçiyor olabilirsin. Bununla tek başına kalmak zorunda değilsin. Sana film önermek yerine, konuşabileceğin birilerine ulaşmanı isteriz.',
    emergency: 'Kendine zarar vermeyi düşünüyorsan ya da biri tehlikedeyse',
    emergencyLine: "112'yi ara",
    social: 'Şiddet, ihmal ya da aile desteği için (7/24, ücretsiz)',
    socialLine: "ALO 183'ü ara",
    friend: 'Güvendiğin birine şimdi bir mesaj atmak da iyi bir başlangıç olabilir.',
  },
  startOver: 'Farklı bir şey yaz',
  errors: {
    analyze: 'Şu an yazdıklarını okuyamadık. Birazdan tekrar dener misin?',
    recommend: 'Önerileri şu an getiremedik. Birazdan tekrar dener misin?',
  },
  credits: {
    tmdb: 'This product uses the TMDB API but is not endorsed or certified by TMDB.',
    deezer: 'Müzikler Deezer listelerinden gelir.',
  },
}
