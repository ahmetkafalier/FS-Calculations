Lastik dosyaları (`.tir`) üreticiye ait gizli veridir ve depoya konmaz (`.gitignore`).

Kullanmak için kendi `.tir` dosyanı bu klasöre kopyala ("Paketteki dosya" listesinde görünür) ya da arayüzden yükle.
Lastik gerektiren testler `VEP_TEST_TIR` ile verilen dosyayı, yoksa bu klasördeki ilk `.tir` dosyasını kullanır; dosya yoksa atlanır.
