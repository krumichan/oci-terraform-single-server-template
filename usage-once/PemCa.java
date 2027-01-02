import java.io.ByteArrayInputStream;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Arrays;

/** 単一の公開 DER が有効な CA であることを検証し、終了コードだけを返す。 */
public final class PemCa {
    private PemCa() {
    }

    /** 標準入力で一つの DER を受け付ける。連結データや末尾の余分なバイトも拒否する。 */
    public static void main(String[] args) {
        int status = 1;
        try {
            byte[] der = System.in.readNBytes(1024 * 1024 + 1);
            var source = new ByteArrayInputStream(der);
            var factory = CertificateFactory.getInstance("X.509");
            var cert = (X509Certificate) factory.generateCertificate(source);
            cert.checkValidity();

            // エンドエンティティや用途の異なる証明書を信頼アンカーに昇格させない。
            boolean[] usage = cert.getKeyUsage();
            if (args.length == 0 && der.length <= 1024 * 1024 && source.available() == 0
                    && Arrays.equals(der, cert.getEncoded()) && cert.getBasicConstraints() >= 0
                    && (usage == null || usage.length > 5 && usage[5])) {
                status = 0;
            }
        } catch (Exception exception) {
            status = 1;
        }
        System.exit(status);
    }
}
