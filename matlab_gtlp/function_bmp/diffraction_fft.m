function I = diffraction_fft(phi)
% 基于fft计算远场衍射分布

N = size(phi);
if min(N)==1
    % 识别出1*N或N*1的1D情况
    N = max(N);
end

if numel(N)>1
    % 2D
    t = exp(1i*phi)/sqrt(prod(N));
    T = fftshift(fft2(fftshift(t)))/sqrt(prod(N));
    I = abs(T).^2;
else
    % 1D
    t = exp(1i*phi)/sqrt(N);
    T = fftshift(fft(fftshift(t)))/sqrt(N);
    I = abs(T).^2;
end
end

