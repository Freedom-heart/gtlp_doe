function [phi,order_ind] = Splitter1D(DoeParm,if_disp)
if nargin<2
    if_disp = 0;
end
% Fourier orders
disp(['N_order = ' num2str(DoeParm.N_order)])
disp(['N_Fourier = ' num2str(DoeParm.N_Fourier)])
% target freq.
f_target = -sind(DoeParm.theta)/DoeParm.lambda:2*sind(DoeParm.theta)/DoeParm.lambda/(DoeParm.N_order-1):sind(DoeParm.theta)/DoeParm.lambda;
% actual freq.
d = DoeParm.unitSize*DoeParm.pixelSize;
f_doe = 1/d/DoeParm.N_Fourier*(-ceil((DoeParm.N_Fourier-1)/2):1:floor((DoeParm.N_Fourier-1)/2));
theta = real(asind(f_doe*DoeParm.lambda));
% find order num
order_ind = [];
idx = zeros(1,2);
for ii=1:length(DoeParm.orders)
    f_tmp = f_target(DoeParm.orders(ii));
    idx(1) = find(f_doe<f_tmp,1,'last');
    idx(2) = find(f_doe>f_tmp,1,'first');
    [~,I] = min(abs(f_doe(idx)-f_tmp));
    order_ind = [order_ind,idx(I)];
end
% Optimization
% phi = RandomSearch1D(DoeParm.N_Fourier,DoeParm.N_step,order_ind,theta,DoeParm.runTimes,if_disp);
% initial value (normalized)
phi = 2*pi*rand(1,DoeParm.N_Fourier);
phi_check = phi;
dphi = 2*pi/255;
if if_disp
    fig = figure('Position',[0 0 400 300]);
end
% start Random Search
for ii=1:DoeParm.runTimes
    ind = randperm(DoeParm.N_Fourier);
    for jj=1:DoeParm.N_Fourier
        f0 = FOM(phi,order_ind);
        phi(ind(jj)) = mod(phi(ind(jj))+dphi, 2*pi);
        f = FOM(phi,order_ind);
        if f>f0
            % worse, go backwards
            phi(ind(jj)) = mod(phi(ind(jj))-2*dphi, 2*pi);
            f = FOM(phi,order_ind);
            if f>f0
                % worse, go backwards
                phi(ind(jj)) = mod(phi(ind(jj))+dphi, 2*pi);
            end
        end
    end
    % show progress
    N_check = 30;
    if mod(ii,N_check)==N_check-1
        t = exp(1i*phi)/sqrt(DoeParm.N_Fourier);
        T = fftshift(fft(fftshift(t)))/sqrt(DoeParm.N_Fourier);
        I = abs(T).^2;
        disp(['Loop# ' num2str(ii)])
        disp(['Rel. Eff: ' num2str(100*I(order_ind)/sum(I)),' %'])
        disp(['Total: ' num2str(100*sum(I(order_ind))/sum(I)),' %'])
        if if_disp
            set(groot,'CurrentFigure',fig);
            stem(theta,I,'linewidth',2); hold on
            stem(theta(order_ind), I(order_ind),'linewidth',2); hold off
            title({['Loop # ' num2str(ii)];['Orders: ' num2str(DoeParm.orders)];['Eff.: ' num2str(sum(I(order_ind))/sum(I))]})
            xlabel('Deg.');ylabel('Eff.');
            grid on
            grid minor
            set(gca, 'linewidth',2, 'fontsize', 18);
            drawnow
        end
        if sum(abs(phi_check-phi))<dphi/2
            break
        else
            phi_check = phi;
        end
    end
end
if if_disp
    close(fig)
end
% convolution with pixel unit
disp(['PitchSize = ' num2str(d) ' um'])
disp(['CellSize  = ' num2str(d*DoeParm.N_Fourier) ' um'])
phi = kron(phi,ones(1,round(DoeParm.unitSize)));
x = (1:length(phi))*DoeParm.pixelSize;
end

function output = FOM(phi,orders)
N_Fourier = length(phi);
% order bool index
I_obj = zeros(1,N_Fourier);
I_obj(orders) = 1/length(orders);
t = exp(1i*phi)/sqrt(N_Fourier);
T = fftshift(fft(fftshift(t)))/sqrt(N_Fourier);
I = abs(T).^2;
output = sum((I-I_obj).^2);
end